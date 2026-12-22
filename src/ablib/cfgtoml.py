"""Configuration base founded on the TOML file format (https://toml.io).

The configuration is loaded from one or more TOML files into a pure python
dictionary: the base configuration (defaults) first, then the user or project
configurations, which may contain only the divergent options. The source file
of every value is tracked, and the values can be converted into the format the
application needs.

Example::

    class AppConfig(cfgtoml.Config):
        CONVERTERS = {
            "editor": lambda v: v.data or os.environ.get("EDITOR", "vi"),
            "paths": {"work_dir": cfgtoml.expand_path},
        }

    cfg = AppConfig(base_files=[APP_DIR / "baseconfig.toml"])
    cfg.load([USER_DIR / "config.toml"])
    cfg.map["paths"]["work_dir"]  # a Path, relative to its source file
"""

import copy
import logging
import tomllib
from collections import namedtuple
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, ClassVar

from ablib import ospath
from ablib.etc import StrPath

logger = logging.getLogger(__name__)

# The encoding for the config files. This should always be utf-8.
CFGFILE_ENCODING = "utf-8"

# Represents an original configuration value, given to the converters: 'data'
# is the value itself and 'src' the file it originates from (None if the value
# is missing in all files).
ConfigValue = namedtuple("ConfigValue", "data src")

# Converters mirroring the TOML tables, see `Config`
type Converters = dict[str, Callable[[ConfigValue], object] | Converters]

# A TOML table; its values are TOML data or, customized, any object
type Table = dict[str, Any]

# The default prefix of table names, which overwrite a table as a unit instead
# of merging it into the table of the previously loaded files.
TABLE_OVERWRITE_PREFIX = "!"

# ============================================================================ #


def expand_path(value: ConfigValue) -> Path | None:
    """Convert a config value to a path, user and variables expanded.

    A relative path is resolved against the dir of its source file. An empty
    value results in `None`.
    """
    if not value.data:
        return None
    path = ospath.expand(str(value.data))
    if not path.is_absolute() and value.src:
        path = Path(value.src).parent / path
    return path


def create_user_config_template(fname: StrPath, title: str) -> None:
    """Create a config template with a comment header if missing or empty.

    Missing parent dirs are created.

    :param fname: Template file.
    :param title: First header line, e.g. 'Myapp Configuration (User)'.
    """
    fname = Path(fname)
    if fname.exists() and fname.stat().st_size:
        return

    header = [
        "# {sep}",
        "# {title}",
        "#",
        "# Missing settings are completed from the defaults.",
        "# The file format is TOML (https://toml.io).",
        "# File encoding must be UTF-8!",
        "# {sep}\n\n",
    ]
    fname.parent.mkdir(parents=True, exist_ok=True)
    fname.write_text(
        "\n".join(header).format(sep="=" * 78, title=title),
        encoding=CFGFILE_ENCODING,
        newline="\n",
    )


# ============================================================================ #


class ConfigError(Exception):
    """Base class for configuration errors."""


class ConfigCustomizationError(ConfigError):
    """A converter failed to customize a configuration value."""


class Config:
    """Configuration base, founded on the TOML file format (https://toml.io).

    It loads the configuration into a pure python dictionary and customizes
    the values by converters. See method :meth:`load` for more info.

    The converters are a nested dictionary mirroring the TOML tables. Each
    converter is called with a :data:`ConfigValue` and returns the customized
    value. A value missing in all files is converted with
    ``ConfigValue(None, None)``, so a converter can provide a default. Define
    them as class attribute :attr:`CONVERTERS` of a subclass or give them as
    argument.
    """

    CONVERTERS: ClassVar[Converters] = {}

    def __init__(
        self,
        base_files: Iterable[StrPath] = (),
        converters: Converters | None = None,
        overwrite_prefix: str = TABLE_OVERWRITE_PREFIX,
    ) -> None:
        """Initialise the configuration.

        :param base_files: Default configuration file(s), always loaded
            before all others.
        :param converters: Converters; default is the class attribute
            CONVERTERS.
        :param overwrite_prefix: Prefix of the table names that overwrite a
            table as a unit.
        """
        self.base_files = list(base_files)
        self.converters = self.CONVERTERS if converters is None else converters
        self.overwrite_prefix = overwrite_prefix

        self._map: Table = {}  # The customized map
        self._org_map: Table = {}  # The original map
        # Maps each config-value to its sourcefile.
        self._source_info: Table = {}

        # Will be set to 'True', after the first successful load.
        self._loaded = False

    def _merge_file(self, fname: Path) -> None:
        """Merge the configuration of file ``fname`` into the existing one.

        Raise :exc:`ConfigError` if it is no valid TOML.
        """
        prefix = self.overwrite_prefix

        def sources(value: object) -> Path | Table:
            if isinstance(value, dict):
                return {k: sources(v) for k, v in value.items()}
            return fname

        def merge(source: Table, target: Table, source_info: Table) -> None:
            for key, value in source.items():
                if isinstance(value, dict):
                    if prefix and key.startswith(prefix):
                        # Overwrite the table as a unit
                        key = key[len(prefix) :]
                    else:
                        if not isinstance(target.get(key), dict):
                            target[key], source_info[key] = {}, {}
                        merge(value, target[key], source_info[key])
                        continue
                target[key] = value
                source_info[key] = sources(value)

        # The toml-file has to be loaded in binary mode.
        with Path(fname).open("rb") as fobj:
            try:
                data = tomllib.load(fobj)
            except tomllib.TOMLDecodeError as err:
                raise ConfigError(f"Invalid TOML in '{fname}': {err}") from err
        merge(data, self._org_map, self._source_info)

    def _customize(self) -> None:
        """Customize the current configuration with the converters."""

        def customize(
            converters: Converters, target: Table, source_info: Table
        ) -> None:
            for key, converter in converters.items():
                if isinstance(converter, dict):
                    if not isinstance(target.get(key), dict):
                        target[key] = {}
                    sub_info = source_info.get(key)
                    if not isinstance(sub_info, dict):
                        sub_info = {}
                    customize(converter, target[key], sub_info)
                    continue

                value = ConfigValue(target.get(key), source_info.get(key))
                try:
                    target[key] = converter(value)
                except Exception as err:
                    raise ConfigCustomizationError(
                        f"Problem with '{key}' in '{value.src}': {err}"
                    ) from err

        customize(self.converters, self._map, self._source_info)

    @property
    def map(self) -> Table:
        """The customized config values.

        If :meth:`load` didn't happen before, the base configuration is loaded
        automatically.
        """
        if not self._loaded:
            self.load()
        return self._map

    @property
    def org_map(self) -> Table:
        """The original config values.

        Without a previous :meth:`load`, the base configuration is loaded.
        """
        if not self._loaded:
            self.load()
        return self._org_map

    @property
    def source_info(self) -> Table:
        """Map each value to its source file, structured as :attr:`org_map`.

        Without a previous :meth:`load`, the base configuration is loaded.
        """
        if not self._loaded:
            self.load()
        return self._source_info

    # ========== #

    def clear(self) -> None:
        """Clear the current configuration and all its stored data."""
        for map_ in (self._map, self._org_map, self._source_info):
            map_.clear()
        self._loaded = False

    def load(
        self, filenames: Iterable[StrPath | None] = (), update: bool = False
    ) -> Table:
        """Load the configuration from the given ``filenames``.

        The files are read in the given order, with last value found taking
        precedence over values read earlier. Tables are merged consecutively:
        existing keys are overwritten and new keys supplemented. If a table
        should be overwritten as a unit, discarding the existing keys, prefix
        its quoted name with :attr:`overwrite_prefix` (default '!'), e.g.
        '["!paths"]'.

        Duplicate files are read only once.

        The base files are always loaded before all others, except if
        ``update`` is `True` and a configuration was loaded already: then the
        files are loaded additional to the existing configuration.

        The original values are stored in :attr:`org_map`, the values
        customized by the converters in the returned :attr:`map`.
        """
        names: list[StrPath | None] = list(filenames)
        if not update or not self._loaded:
            names = [*self.base_files, *names]
            self.clear()
        elif not names:
            return self._map

        # Ensure unique files, remove duplicates.
        paths: list[Path] = []
        for name in names:
            if name:
                path = Path(name).resolve()
                if path not in paths:
                    paths.append(path)

        for path in paths:
            logger.debug("Read configuration file '%s'.", path)
            self._merge_file(path)

        # The customized map must be separated from the original one.
        self._map = copy.deepcopy(self._org_map)
        self._customize()

        self._loaded = True
        return self._map
