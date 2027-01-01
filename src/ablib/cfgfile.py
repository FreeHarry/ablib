"""Save and load app settings in option files.

An option file resembles a config file, but may have options before the first
section. The values are JSON strings.
"""

import ast
import atexit
import contextlib
import copy
import json
import logging
import os
import sys
import tempfile
import time
from collections import OrderedDict, UserDict, namedtuple
from collections.abc import Callable, Collection, Iterable, Mapping
from pathlib import Path
from typing import Any, cast

from ablib.etc import CFGFILE_ENCODING, StrPath

logger = logging.getLogger(__name__)

# Data store for holding the values/instructions of a transform table row
_TransformTableValues = namedtuple(
    "TransformTableValues",
    ["name", "typ", "py2json", "json2py"],
)

# Converters of a transform type; each takes the registered type's data
type Converter = Callable[[Any], object]

# JSON-serialisable data
type JsonData = (
    str | int | float | bool | list[JsonData] | dict[str, JsonData] | None
)

# ============================================================================ #
# Helper function


def getwritabledir(dirs: StrPath | Iterable[StrPath], fname: str = "") -> Path:
    """Return the first writable dir for option files, creating it if needed.

    Without one, the working directory is returned.

    :param dirs: A dir or several dirs.
    :param fname: Optional filename; if given and the file exists, its
        writability is checked.
    """
    if isinstance(dirs, (str, os.PathLike)):
        dirs = [dirs]

    for dname in map(Path, dirs):
        dname = dname.absolute()
        try:
            # Test existing dir
            if dname.exists():
                # Without fname, dname / fname would be dname itself
                testpath = dname / fname
                if fname and testpath.is_file():
                    # Test writability of file
                    testpath.rename(testpath)
                    if not os.access(testpath, os.W_OK):
                        raise OSError("no write access")
                else:
                    # Test writability of dir
                    with tempfile.TemporaryFile(dir=dname):
                        pass
            else:
                dname.mkdir(parents=True)
            return dname
        except OSError:
            continue

    return Path.cwd()


def load_legacy(fname: StrPath, sep: str = "=") -> dict[Any, Any]:
    """Return the options of a legacy hhlib option file.

    The format is that of the predecessor library hhlib (module hhConfigParser):
    every option is written as ``repr(key) = repr(value)``; following lines
    starting with ``~`` continue the value. Use it to migrate old option files
    once.

    :param fname: File name of the legacy option file.
    :param sep: Separator between key and value.
    :raises ValueError: If the first option line is a continuation.
    """
    data = Path(fname).read_bytes()
    try:
        text = data.decode(CFGFILE_ENCODING)
    except UnicodeDecodeError:
        text = data.decode("latin-1")  # very old files are latin-1 encoded

    buf: list[list[Any]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line and not line.startswith(("*", "#")):
            if line.startswith("~"):
                if not buf:
                    raise ValueError(
                        f"{fname}, line {lineno}: continuation line without an "
                        "option"
                    )
                buf[-1][1] += line[1:].strip()
            else:
                buf.append(list(_split_legacy_option(line, sep)))

    return {key: ast.literal_eval(value) for key, value in buf}


def _split_legacy_option(line: str, sep: str) -> tuple[object, str]:
    """Return the key and the value string of a legacy option line.

    The key is a Python literal, so the line is split at the first separator
    after a valid key (a key like ``'a=b'`` contains the separator). Raise
    :exc:`ValueError` if there is no valid key.
    """
    pos = line.find(sep)
    while pos >= 0:
        try:
            key = ast.literal_eval(line[:pos].strip())
        except (SyntaxError, ValueError):
            pos = line.find(sep, pos + len(sep))
        else:
            return key, line[pos + len(sep) :].strip()
    raise ValueError(f"invalid option line: {line!r}")


# ============================================================================ #


class ConfigFileError(Exception):
    """Base class for option file errors."""

    pass


class OptionError(ConfigFileError):
    """Raised if an option name can't be saved."""

    pass


class TransformError(ConfigFileError):
    """Raised if data can't be transformed from or to JSON."""

    pass


class TransformTableError(ConfigFileError):
    """Raised if a type or name is already registered."""

    pass


# ============================================================================ #


class TransformTable:
    """Mapping of Python types to JSON-serialisable data and back.

    It makes types usable that JSON normally excludes.
    """

    def __init__(self) -> None:
        self._py2json_table: dict[type, _TransformTableValues] = {}
        self._json2py_table: dict[str, _TransformTableValues] = {}
        for args in self._defaults():
            self.register_transform_type(*args)

    def _defaults(self) -> list[tuple[str, type, Converter, Converter]]:
        """Return the arguments of the types registered by default.

        The wx types are missing if wxPython isn't installed.
        """
        defaults: list[tuple[str, type, Converter, Converter]] = [
            # Name, type, py2json, json2py
            ("bytes", bytes, lambda b: b.decode(), lambda s: s.encode()),
            ("Path", Path, lambda x: x.as_posix(), Path),
            ("OrderedDict", OrderedDict, dict, OrderedDict),
            ("UserDict", UserDict, dict, UserDict),
            ("set", set, list, set),
            ("tuple", tuple, list, tuple),
        ]
        try:
            import wx  # noqa: PLC0415 - optional, only for the wx types
        except ImportError:
            return defaults
        return [
            *defaults,
            (
                "wx.Colour",
                wx.Colour,
                lambda c: list(c.Get(includeAlpha=True)),
                lambda v: wx.Colour(*v),
            ),
            ("wx.Point", wx.Point, list, wx.Point),
            ("wx.Rect", wx.Rect, list, wx.Rect),
            # The stubs miss the constructor from a sequence
            ("wx.Size", wx.Size, list, cast("Converter", wx.Size)),
        ]

    def register_transform_type(
        self, name: str, typ: type, py2json: Converter, json2py: Converter
    ) -> None:
        """Register a type with its functions for saving and loading.

        :param name: Data name; it appears in the JSON string and identifies the
            type when loading.
        :param typ: Data type to support, including its subclasses.
        :param py2json: Function that turns a Python object into a
            JSON-serialisable one.
        :param json2py: Function that turns the JSON data back into the Python
            object.
        :raises TransformTableError: If ``typ`` or ``name`` is already
            registered.
        """
        values = _TransformTableValues(name, typ, py2json, json2py)
        if typ in self._py2json_table:
            raise TransformTableError(f"Type '{typ!s}' already registered")
        if name in self._json2py_table:
            raise TransformTableError(f"Name '{name}' already registered")
        self._py2json_table[typ] = values
        self._json2py_table[name] = values

    def has_type(self, typ: type) -> bool:
        """Return `True` if exactly this type is registered."""
        return typ in self._py2json_table

    def has_name(self, name: str) -> bool:
        """Return `True` if the data name is registered."""
        return name in self._json2py_table

    def get_values_to_type(self, typ: type) -> _TransformTableValues:
        """Return the table values of the type."""
        return self._py2json_table[typ]

    def get_values_to_name(self, name: str) -> _TransformTableValues:
        """Return the table values of the data name."""
        return self._json2py_table[name]

    def get_supertype(self, typ: type) -> type | None:
        """Return the registered superclass of ``typ``, or `None`."""
        for supertyp in self._py2json_table:
            if issubclass(typ, supertyp):
                return supertyp
        return None


class DataTransformer:
    """Transformer between Python objects and JSON strings."""

    def __init__(self, ttable: TransformTable | None = None) -> None:
        """Use the default transform table without ``ttable``."""
        self.ttable = ttable or TransformTable()

    def __prep2json(self, data: object) -> JsonData:
        """Return the data in a JSON-serialisable form.

        Raise :exc:`TransformError` if a type isn't supported.
        """
        # This buffer holds the supertypes to the visited data types.
        # A supertype is the first matching type inside the transform table
        # from which the given data type is a subclass. It will be
        # filled dynamical and storing it improves the speed perceptible.
        supertypes: dict[type, type | str | None] = {}

        # Recursive transform function
        def transform(data: object) -> JsonData:
            typ = type(data)

            # Perform data type translations to registered types in transform
            # table. This checks the exact type of the data.
            if self.ttable.has_type(typ):
                values = self.ttable.get_values_to_type(typ)
                return {values.name: transform(values.py2json(data))}

            # Same as before but it performs data also according its
            # superclasses represented over its supertypes.
            supertyp = supertypes.get(typ, "-")
            if supertyp == "-":
                supertyp = self.ttable.get_supertype(typ)
                supertypes[typ] = supertyp
            if isinstance(supertyp, type):
                values = self.ttable.get_values_to_type(supertyp)
                return {values.name: transform(values.py2json(data))}

            # Default json serializing types are remain untranslated
            if data is None or isinstance(data, (str, int, float, bool)):
                return data
            elif isinstance(data, list):
                return [transform(item) for item in data]
            elif isinstance(data, dict):
                return {"dict": transform([[k, v] for k, v in data.items()])}
            else:
                raise TransformError(f"Forbidden type {typ!r} in object")

        transform_data = transform(data)
        return transform_data

    def __transform2py(self, dic: dict[str, Any]) -> object:
        """Transform a JSON object back to its Python type.

        Raise :exc:`TransformError` if the type is unknown.
        """
        if len(dic) == 1:
            name, value = next(iter(dic.items()))
            if name == "dict":
                return dict(value)
            elif not self.ttable.has_name(name):
                raise TransformError(f"Forbidden type {name!r} in object")
            return self.ttable.get_values_to_name(name).json2py(value)
        raise TransformError("Type not identifiable; to much keys in object")

    def to_json(self, py_data: object) -> str:
        """Return the Python data as JSON string.

        Raise :exc:`TransformError` if a type isn't supported.
        """
        return json.dumps(self.__prep2json(py_data), ensure_ascii=False)

    def to_py(self, json_string: str) -> object:
        """Return the Python data of the JSON string.

        Raise :exc:`TransformError` if a type name is unknown.
        """
        return json.loads(json_string, object_hook=self.__transform2py)


# ============================================================================ #


# Option values are any data the transform table supports
def _copy_value(value: object) -> object:
    """Return a deep copy, or the value itself if it can't be copied."""
    try:
        return copy.deepcopy(value)
    except (TypeError, copy.Error):  # e.g. a wx.Font
        return value


class CfgFile(dict[str, Any]):
    """Options of an option file, as a dict."""

    def __init__(
        self,
        fname: StrPath,
        title: str = "",
        save_at_system_exit: bool = True,
        ttable: TransformTable | None = None,
        grouping: bool = True,
    ) -> None:
        """Set the file and how to save it.

        :param fname: File name.
        :param title: Title for the header of the option file.
        :param save_at_system_exit: Save the file at system exit.
        :param ttable: Transform table; `None` uses the default table.
        :param grouping: Save options named like ``group/option`` in sections.
            Sections are always read when loading.
        """
        super().__init__()

        self.fname = fname
        self.__check_fname_ext(self.fname)

        self.title = title
        self.save_at_system_exit = save_at_system_exit
        self.transformer = DataTransformer(ttable)
        self.grouping = grouping

        # Temporary instance buffer for discarded options; it is used at
        # calling self.tidy
        self.discarded: dict[str, Any] = {}

        # Marker definitions
        self.separator = "="
        self.annotator = "#"
        self.categorator = "/"
        self.groupmarker = "[]"

        self.__register_exit_func()

    def __register_exit_func(self) -> None:
        """Save the file at system exit."""
        if self.save_at_system_exit:
            atexit.register(self.save)

    def __check_fname_ext(self, fname: Path) -> None:
        """Rename an existing file without extension to ``fname``.

        It applies only if ``fname`` has an extension and doesn't exist.
        """
        fname_wo_ext = fname.with_suffix("")
        if (
            fname != fname_wo_ext
            and fname_wo_ext.is_file()
            and not fname.exists()
        ):
            with contextlib.suppress(OSError):
                fname_wo_ext.rename(fname)

    def __remove_file(self, fname: StrPath | None) -> None:
        """Remove the file; a missing one and errors are ignored."""
        if fname:
            with contextlib.suppress(OSError):
                Path(fname).unlink(missing_ok=True)

    def __warning(
        self, err: Exception, category: str, details: str = ""
    ) -> None:
        """Write a warning to stderr."""
        warning = f"Warning in module {__name__} at {category}: {err!r}"
        if details:
            warning += f". {details}"
        sys.stderr.write(f"{warning}\n")

    def __get_file_header(self) -> str:
        """Return the header of the option file."""
        appname = (self.title and f" of {self.title}") or ""
        border = f"{self.annotator} {'=' * 78}"
        header = [
            border,
            f"{self.annotator} Configuration file{appname}",
            "{} Updated at {} on platform {}".format(
                self.annotator, time.ctime().replace("  ", " "), sys.platform
            ),
            border,
        ]
        return "\n".join(header) + "\n\n"

    # ========== #

    def rename(self, old2new: Mapping[str, str]) -> None:
        """Rename options as given in a dict like ``{old_name: new_name}``."""
        if self:
            for old, new in old2new.items():
                if old in self and old != new:
                    self[new] = self.pop(old)

    def tidy(self, default: Collection[str], sort: bool = False) -> None:
        """Move all options not in ``default`` to :attr:`discarded`.

        ``default`` holds the option names, e.g. the dict of the default
        options. ``sort`` also sorts the options, see :meth:`sort`.
        """
        for opt in list(self.keys()):
            if opt not in default:
                self.discarded[opt] = self.pop(opt)
        if sort:
            self.sort(default)

    def sort(self, default: Iterable[str]) -> None:
        """Sort the options in the order of ``default``, others at the end.

        ``default`` holds option names, e.g. the dict of the default options.
        Raise :exc:`KeyError` if one of them doesn't exist.
        """
        sorted_dict = {opt: self[opt] for opt in default}
        sorted_dict.update(self)
        self.clear()
        self.update(sorted_dict)

    def reset(self, default: Mapping[str, Any], *names: str) -> None:
        """Reset the named options, or all, to copies of the default values."""
        for opt in default:
            if not names or opt in names:
                self[opt] = _copy_value(default[opt])

    def load(
        self,
        default: Mapping[str, Any] | None = None,
        tidy: bool = False,
        sort: bool = False,
    ) -> Exception | None:
        """Load the options from the file; return an error, if any.

        The options are cleared before. ``default``, a dict of the default
        options, supplies copies for missing ones. Only with it, ``tidy``
        discards all others and ``sort`` sorts them in its order.
        """
        # Load options from file
        error: Exception | None = None
        try:
            self.clear()
            if self.fname.exists():
                with self.fname.open(encoding=CFGFILE_ENCODING) as fobj:
                    active_group = None
                    gm1, gm2 = self.groupmarker[0], self.groupmarker[-1]
                    for lineno, line in enumerate(fobj, 1):
                        if lineno == 1:
                            line = line.removeprefix("\ufeff")  # BOM
                        line = line.strip()
                        if not line or line.startswith(self.annotator):
                            continue
                        elif line.startswith(gm1) and line.endswith(gm2):
                            if self.separator not in line:
                                active_group = line[1:-1].strip()
                        else:
                            try:
                                opt, value = line.split(self.separator, 1)
                            except ValueError:  # invalid line
                                continue
                            if not opt or opt.startswith(gm1):
                                continue  # invalid lines are ignored
                            if active_group:
                                opt = f"{active_group}{self.categorator}{opt}"
                            elif opt.startswith(self.categorator):
                                continue
                            opt = opt.strip()
                            try:
                                py_value = self.transformer.to_py(value.strip())
                                self[opt] = py_value
                            except Exception as err:  # of any converter
                                logger.debug(err, exc_info=True)
                                error = err
                                self.__warning(
                                    err,
                                    category="loading",
                                    details=(
                                        f"Problem in line {lineno!r} at "
                                        f"option {opt!r}. Set to default."
                                    ),
                                )

        except Exception as err:
            logger.debug(err, exc_info=True)
            error = err
            self.__warning(err, category="loading")

        if default:
            # Update to default options
            for opt in default:
                if opt not in self:
                    self[opt] = _copy_value(default[opt])

            # Tidy obsolete options and maybe do also sort
            if tidy:
                self.tidy(default, sort=sort)
            elif sort:
                self.sort(default)

        return error

    def save(self) -> Exception | None:
        """Save the options to the file; return an error, if any.

        After an error, the existing file is kept.
        """
        error: Exception | None = None
        temp_fname = None
        try:
            fdir = self.fname.parent
            fdir.mkdir(parents=True, exist_ok=True)

            # Save options to file; work with tempfile
            with tempfile.NamedTemporaryFile(
                "w", dir=fdir, encoding=CFGFILE_ENCODING, delete=False
            ) as fobj:
                temp_fname = fobj.name
                active_group = None
                gm1, gm2 = self.groupmarker[0], self.groupmarker[-1]

                # This sorter is very important for a correct
                # saving/loading process!
                def opt_sorter(key: str) -> bool:
                    # The names are checked below
                    return self.grouping and self.categorator in str(key)

                fobj.write(self.__get_file_header())
                for opt in sorted(self, key=opt_sorter):
                    if not isinstance(opt, str):
                        raise OptionError("option is not a string")
                    elif opt != opt.strip():
                        raise OptionError("option enclosed in white spaces")
                    elif self.separator in opt:
                        raise OptionError("separator in option")
                    elif "\n" in opt or "\r" in opt:
                        raise OptionError("line break in option")
                    elif opt.startswith(self.annotator):
                        raise OptionError("option starts with annotator")
                    elif opt.startswith(self.categorator):
                        raise OptionError("option starts with categorator")

                    value = self[opt]
                    if self.grouping and self.categorator in opt:
                        # Option grouping ...
                        group, opt = opt.split(self.categorator, 1)
                        if group != group.strip() or opt != opt.strip():
                            raise OptionError("white spaces around categorator")
                        if group != active_group:
                            fobj.write("\n")
                            fobj.write(f"{gm1}{group}{gm2}\n")
                            active_group = group

                    # Otherwise the line is ignored when loading
                    if not opt:
                        raise OptionError("option without a name")
                    elif opt.startswith((gm1, self.annotator)):
                        raise OptionError(
                            "option starts with group marker or annotator"
                        )

                    json_value = self.transformer.to_json(value)
                    fobj.write(f"{opt}{self.separator}{json_value}\n")

            # Make tempfile a real file
            Path(temp_fname).replace(self.fname)

        except Exception as err:
            logger.debug(err, exc_info=True)
            error = err
            self.__warning(err, category="saving")
            self.__remove_file(temp_fname)

        return error

    @property
    def fname(self) -> Path:
        """Return the path of the option file."""
        return self._fname

    @fname.setter
    def fname(self, value: StrPath) -> None:
        self._fname = Path(value)
