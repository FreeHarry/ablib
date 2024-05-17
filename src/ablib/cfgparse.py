# ============================================================================ #
# Author and Copyright © 2021-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Config file loading, parsing and transformation.
"""

import ast
import configparser
import os
from pathlib import Path

CFGFILE_ENCODING = encoding = "utf-8"

# ============================================================================ #


def save_eval(expr_str, is_raw=False):
    """Safely evaluate an expression string containing a Python literal or
    container display. If ``is_raw`` is `False` casting it as a raw string. It
    uses internally `ast.literal_eval`.
    """
    if not is_raw:
        expr_str = expr_str.encode("unicode-escape").decode()
    return ast.literal_eval(expr_str)


def expand_path(path, base=None, missing_ok=False):
    """Return the ``path`` with environment variables expanded and resolved. In
    case of path is relative and ``base`` is given, the path will be interpreted
    relative to it. Otherwise it is interpreted relative to the current working
    directory. If ``missing_ok`` is `True`, `FileNotFoundError` exceptions are
    ignored.
    """
    org_path = path
    if base is not None:
        path = Path(base, os.path.expanduser(os.path.expandvars(path)))
    else:
        path = Path(os.path.expanduser(os.path.expandvars(path)))
    path = path.resolve()
    if not missing_ok and not path.exists():
        raise FileNotFoundError(f"Path {org_path} doesn't exist!")
    return path


# ============================================================================ #


class ConfigValueError(Exception):
    """Special configfile exception, e.g if an option value is in a wrong
    format."""

    pass


class Config:
    """Simplified configuration base, founded on the class
    `configparser.ConfigParser`.

    It loads the configuration into a pure python dictionary, which can be
    modified with the method `self.convert`. This method takes the arguments
    ``section, option, value`` and expected to return it in the same way, but
    maybe converted/adapted.

    Note: Configuration values are interpreted as Python literals for which
    `ast.literal_eval` is used under the hood. Defining values in a
    configuration files makes it necessary to respect these syntax rules for
    Python literals.
    """

    def __init__(self):
        self.parser = None
        self.raw = {}
        self.modified = {}

    def __add(self, section, option, value):
        self.raw.setdefault(section, {})[option] = value
        value = save_eval(value) if value else ""

        ret = self.convert(section, option, value)
        self.modified.setdefault(ret[0], {})[ret[1]] = ret[2]

    # ========== #

    def convert(self, section, option, value):
        """Method does simply nothing here and return the arguments untouched.
        But this can be overridden in a subclass (derived class).
        """
        return section, option, value

    def load(self, filenames, update=False, encoding=CFGFILE_ENCODING):
        """Load the configuration from the given `list` of ``filenames`` with
        the given ``encoding``. If ``encoding`` is `None` the default platform
        encoding is used. The files will be loaded one after each other. E.g the
        first can be the default configuration, while the others are specified
        configurations, which may contain only the divergent options. The files
        are read in the given order, with last value found taking precedence
        over values read earlier.

        The configuration format must be the same as it is needed for the class
        `configparser.ConfigParser`. Option values are interpreted as Python
        literals. You may use e.g. strings, numbers, tuples, lists, dicts.
        Strings are evaluated as `raw` strings.

        If ``update`` is `True` the new configurations are loaded additional to
        the maybe already existing ones from a previous loading.

        Return a `list` of errors. If no errors are occurred this list is empty.
        """
        if not update or self.parser is None:
            self.parser = configparser.ConfigParser(interpolation=None)
            self.raw.clear()
            self.modified.clear()

        # Ensure unique files, remove duplicates.
        paths = []
        for name in filenames:
            if name:
                path = Path(name).resolve()
                if path not in paths:
                    paths.append(path)
        filenames = paths

        # Read the file(s)
        errors = []
        self.parser.optionxform = lambda option: option
        for fname in filenames:
            try:
                self.parser.read(fname, encoding=encoding)
            except Exception as err:
                errors.append(err)

        # Perform value type evaluations and do necessary adaptions
        for section in self.parser.sections():
            for pair in self.parser.items(section):
                option, value = pair
                try:
                    self.__add(section.strip(), option.strip(), value.strip())
                except Exception as err:
                    msg = "Invalid value in option {}.{} -> {}".format(
                        section, option, err
                    )
                    try:
                        raise ConfigValueError(msg)
                    except Exception as err:
                        errors.append(err)
        return errors


class GlobalConfig(Config):
    """Represent the global base configuration for the tool. See also class
    `Config` from which it is derived.
    """

    def get_logging_options(self, section="logging"):
        """Return only the logging options according the given section.

        It ensures to get the logging options more error-tolerant and allows to
        establish logging also if there are errors in other locations of the
        configfile.
        """
        options = {}
        for option in self.raw.get(section, []):
            try:
                value = self.modified[section][option]
            except Exception:
                raw_value = self.raw[section][option].strip("\"'\t ")
                value = self.convert(section, option, raw_value)[2]
            options[option] = value

        return options

    def convert(self, section, option, value):
        """Convert the arguments into the needed format and return it again.

        This function represents all necessary conversions, to have the settings
        in the proper format. It takes the original values for ``section,
        option, value`` and return them modified if needed.

        It should be extended if new settings were added to the global
        configuration and converting is required for these.
        """
        if section == "logging":
            if option == "logfile":
                value = expand_path(value, missing_ok=True)
        elif section == "ilm":
            if option == "bin_dir":
                value = expand_path(value)
        elif section == "tessy":
            if option == "bin_dir":
                value = expand_path(value)

        return section, option, value
