# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Write option files for saving and loading app settings.

The structure is very similar to a config file structure, with the difference
of having single options before any sections. The values are always
serialized json strings.
"""

import ast
import atexit
import json
import os
import shutil
import sys
import tempfile
import time
from collections import OrderedDict, UserDict, namedtuple
from pathlib import Path

import wx

# Data store for holding the values/instructions of a transform table row
_TransformTableValues = namedtuple(
    "TransformTableValues",
    ["name", "typ", "py2json", "json2py"],
)

# ============================================================================ #
# Helper function


def _test_options():
    """Return a dictionary of options for testing purpose"""
    return {
        "01": None,
        "02": True,
        "03": False,
        "04": 999,
        "05": 999.999,
        "06": "'String'",
        "07": "'String with special chars: öäüß^^°$§%$µ'",
        "08": """'"Docstring"'""",
        "09": (
            None,
            True,
            False,
            999,
            -999.999,
            "'String'",
            """'"Docstring"'""",
        ),
        "10": [
            None,
            True,
            False,
            999,
            999.999,
            "'String'",
            """'"Docstring"'""",
        ],
        "11": [(), [[1, 2, 3, 4]], {"Test": 1234, "(1, 2, 3)": "Ja/Nein"}],
        "12": [wx.Point(12, 13), wx.Size(-1, -1), wx.Rect(-1, -1, -1, -1)],
        "13": r"c:\winnt\system32\test",
        "14": {"1": 2},
        "15": {"öäü": "♥♫☻"},
        "16": set([None, True, False, 999, "'String'", """'"Docstring"'"""]),
        "17": OrderedDict([("öäü", "♥♫☻"), (1, "HALLO")]),
        "18": ["I'am  list", OrderedDict([("öäü", "♥♫☻"), (1, "HALLO")])],
        "19": Path(r"c:\winnt\system32\test"),
        "20": [Path(r"c:\windows"), Path(r"./testpath")],
        "group_1/01": None,
        "group_1/02": True,
        "group_1/03": False,
        "group_2/further/parts/etc": r"c:\winnt\system32\test",
    }


def getwritabledir(dirs, fname=""):
    """
    Helper function, to find (and create) a writable dir for option file(s).
    Returns the first potential usable one.
    dirs = a list of dirs
    fname = optional filename; when is given the writability of file will be
            checked, if it exists
    """
    if isinstance(dirs, str):
        dirs = [dirs]

    for dname in dirs:
        dname = os.path.abspath(dname)
        try:
            # Test existing dir
            if os.path.exists(dname):
                testpath = os.path.join(dname, fname)
                if os.path.isfile(testpath):
                    # Test writablelity of file
                    os.rename(testpath, testpath)
                    if not os.access(testpath, os.W_OK):
                        raise OSError("no write access")
                else:
                    # Test writablelity of dir
                    with tempfile.TemporaryFile(dir=dname):
                        pass
            else:
                # Create new path
                os.makedirs(dname)
            return dname
        except OSError:
            continue

    return os.path.abspath(os.getcwd())


def load_legacy(fname, sep="="):
    """
    Helper function, to load an option file in the legacy text format of the
    predecessor library hhlib (module hhConfigParser) and return its options
    as dict. Every option is written as "repr(key) = repr(value)"; following
    lines starting with "~" continue the value. It can be used to migrate old
    option files once.
    fname = file name of the legacy option file
    sep = separator between key and value
    """
    with open(fname, "rb") as fobj:
        data = fobj.read()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")  # very old files are latin-1 encoded

    buf = []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line and not line.startswith(("*", "#")):
            if line.startswith("~"):
                if not buf:
                    raise ValueError(
                        "{}, line {}: continuation line without an "
                        "option".format(fname, lineno)
                    )
                buf[-1][1] += line[1:].strip()
            else:
                buf.append(list(_split_legacy_option(line, sep)))

    return {key: ast.literal_eval(value) for key, value in buf}


def _split_legacy_option(line, sep):
    """
    Return the key and the value string of a legacy option line. The key is
    a Python literal, so it is split at the first separator after a valid
    key (a key like 'a=b' contains the separator).
    """
    pos = line.find(sep)
    while pos >= 0:
        try:
            key = ast.literal_eval(line[:pos].strip())
        except (SyntaxError, ValueError):
            pos = line.find(sep, pos + len(sep))
        else:
            return key, line[pos + len(sep) :].strip()
    raise ValueError("invalid option line: {!r}".format(line))


# ============================================================================ #


class ConfigFileError(Exception):
    """Class for configfile errors"""

    pass


class OptionError(Exception):
    """Class for option data errors"""

    pass


class TransformError(Exception):
    """Class for option data transform errors"""

    pass


class TransformTableError(Exception):
    """Class for option data transform table errors"""

    pass


# ============================================================================ #


class TransformTable:
    def __init__(self):
        """
        The transform table is the mediator between a python structure
        and a json-serializable python structure. It helps to serialize
        python objects which are normally excluded at serializing.
        """
        self._py2json_table = {}
        self._json2py_table = {}
        for args in self._defaults():
            self.register_transform_type(*args)

    def _defaults(self):
        """Return the default transform values/instructions"""
        return [
            # Name, type, py2json, json2py
            ("bytes", bytes, lambda b: b.decode(), lambda s: s.encode()),
            ("Path", Path, lambda x: x.as_posix(), Path),
            ("OrderedDict", OrderedDict, dict, OrderedDict),
            ("UserDict", UserDict, dict, UserDict),
            ("set", set, list, set),
            ("tuple", tuple, list, tuple),
            (
                "wx.Colour",
                wx.Colour,
                lambda c: list(c.Get(includeAlpha=True)),
                lambda v: wx.Colour(*v),
            ),
            ("wx.Point", wx.Point, list, wx.Point),
            ("wx.Rect", wx.Rect, list, wx.Rect),
            ("wx.Size", wx.Size, list, wx.Size),
        ]

    def register_transform_type(self, name, typ, py2json, json2py):
        """
        Register a transform type and its values.
        name = The data name. It will appear inside the json stream and used
               as loading recognition.
        typ = The data type. It presents the exact data type which should be
              supported or a subclass of it.
        py2json = A function that transforms a python object to an object
                  that is valid for json serializing.
        json2py = A function that transforms designated data back into the
                  desired python data.
        """
        values = _TransformTableValues(name, typ, py2json, json2py)
        if typ in self._py2json_table:
            raise TransformTableError(
                "Type '{}' already registered".format(str(typ))
            )
        self._py2json_table[typ] = values
        if name in self._json2py_table:
            raise TransformTableError(
                "Name '{}' already registered".format(name)
            )
        self._json2py_table[name] = values

    def has_type(self, typ):
        """Return `True` if the given data type is registered in table"""
        return typ in self._py2json_table

    def has_name(self, name):
        """Return `True` if the given data name is registered in table"""
        return name in self._json2py_table

    def get_values_to_type(self, typ):
        """Return the table values to the given data type"""
        return self._py2json_table[typ]

    def get_values_to_name(self, name):
        """Return the table values to the given data name"""
        return self._json2py_table[name]

    def get_supertype(self, typ):
        """
        Return the typ of a registered superclass according to the given data
        type. If none is found return `None`.
        """
        for supertyp in self._py2json_table:
            if issubclass(typ, supertyp):
                return supertyp


class DataTransformer:
    def __init__(self, ttable=None):
        """
        This class manage the tranforming between the python and json format
        regarding to the given transform table.
        ttable = the transform table; if None the default table is used
        """
        self.ttable = ttable or TransformTable()

    def __prep2json(self, data):
        """Prepare the given data for serializing into json"""
        # This buffer holds the supertypes to the visited data types.
        # A supertype is the first matching type inside the transform table
        # from which the given data type is a subclass. It will be
        # filled dynamical and storing it improves the speed perceptible.
        supertypes = {}

        # Recursive transform function
        def transform(data):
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
            if supertyp is not None:
                values = self.ttable.get_values_to_type(supertyp)
                return {values.name: transform(values.py2json(data))}

            # Default json serializing types are remain untranslated
            if data is None:
                return data
            elif isinstance(data, (str, int, float, bool)):
                return data
            elif isinstance(data, list):
                return list(transform(item) for item in data)
            elif isinstance(data, dict):
                return {"dict": transform([[k, v] for k, v in data.items()])}
            else:
                raise TransformError(
                    "Forbidden type {!r} in object".format(typ)
                )

        transform_data = transform(data)
        return transform_data

    def __transform2py(self, dic):
        """Json object hook for transform back to the python format"""
        if len(dic) == 1:
            name, value = list(dic.items())[0]
            if name == "dict":
                return dict(value)
            elif not self.ttable.has_name(name):
                raise TransformError(
                    "Forbidden type {!r} in object".format(name)
                )
            return self.ttable.get_values_to_name(name).json2py(value)
        raise TransformError("Type not identifiable; to much keys in object")

    def to_json(self, py_data):
        """Transform the given python data to a json string"""
        return json.dumps(self.__prep2json(py_data), ensure_ascii=False)

    def to_py(self, json_string):
        """Transform the given json string to python data"""
        return json.loads(json_string, object_hook=self.__transform2py)


# ============================================================================ #


class CfgFile(dict):
    def __init__(
        self,
        fname,
        title="",
        save_at_system_exit=True,
        ttable=None,
        grouping=True,
    ):
        """
        Initialize the option file and inherit from dictionary.
        fname = file name
        title = the title of the option file header
        save_at_system_exit = save the file at system exit
        ttable = the transform table; if None the default table is used
        grouping = if True, options are considered the categorator char within
                   the option name and will be saved grouped. Default is True.
                   Remark: At loading, groups never will be ignored!
        """
        super().__init__()

        self.fname = fname
        self.__check_fname_ext(fname)

        self.title = title
        self.save_at_system_exit = save_at_system_exit
        self.transformer = DataTransformer(ttable)
        self.grouping = grouping

        # Temporary instance buffer for discarded options; it is used at
        # calling self.tidy
        self.discarded = {}

        # Marker definitions
        self.separator = "="
        self.annotator = "#"
        self.categorator = "/"
        self.groupmarker = "[]"

        self.__register_exit_func()

    def __register_exit_func(self):
        """Register the exit function"""
        if self.save_at_system_exit:
            atexit.register(self.save)

    def __check_fname_ext(self, fname):
        """
        Ensure to have a file extension if file name has one and there exist
        already the same file name without extension.
        Maybe just temporary!?
        """
        fname_wo_ext = os.path.splitext(fname)[0]
        if fname != fname_wo_ext:
            if os.path.exists(fname_wo_ext):
                if not os.path.exists(fname):
                    try:
                        os.rename(fname_wo_ext, fname)
                    except OSError:
                        pass

    def __remove_file(self, fname):
        """Remove the given file silently and suppress exceptions"""
        try:
            if fname and os.path.exists(fname):
                os.remove(fname)
        except OSError:
            pass

    def __warning(self, err, category, details=""):
        """Output an warning to stderr"""
        warning = "Warning in module {} at {}: {!r}".format(
            __name__, category, err
        )
        if details:
            warning += ". {}".format(details)
        sys.stderr.write("{}\n".format(warning))

    def __get_file_header(self):
        """Build and return the option file header"""
        appname = self.title and " of {}".format(self.title) or ""
        border = "{a}{l}{a}".format(a=self.annotator, l="=" * 77)
        header = [
            border,
            "{} Configuration file{}".format(self.annotator, appname),
            "{} Updated at {} on platform {}".format(
                self.annotator, time.ctime().replace("  ", " "), sys.platform
            ),
            border,
        ]
        return "\n".join(header) + "\n\n"

    # ========== #

    def rename(self, old2new):
        """
        Rename options.
        old2new = a dict like {old_option_name:new_option_name}
        """
        if self:
            for old, new in old2new.items():
                if old in self and old != new:
                    self[new] = self.pop(old)

    def tidy(self, default, sort=False):
        """
        Tidy all options and discard all that not exist in default. Discarded
        options will be saved to the instance buffer self.discarded'.
        default = any iterable that presents default options
        sort = if True, sort the options to the given default
        """
        for opt in list(self.keys()):
            if opt not in default:
                self.discarded[opt] = self.pop(opt)
        if sort:
            self.sort(default)

    def sort(self, default):
        """
        Sort all options to the given default. Overhanging options will be
        attached at the end.
        default = any iterable that presents default options
        """
        sorted_dict = {}
        for opt in default:
            sorted_dict[opt] = self.pop(opt)
        if self:
            sorted_dict.update(self)
            self.clear()
        self.update(sorted_dict)

    def reset(self, default, *names):
        """
        Reset all options from default dict.
        default = a dict that presents default options
        names = if no names are given, all options become reset, except the
                given options names
        """
        for opt in default:
            if not names or opt in names:
                self[opt] = default[opt]

    def load(self, default=None, tidy=False, sort=False):
        """
        Load data from the physical file. It returns None or an error object if
        the operation failed.
        default = a dict that presents default options
        tidy = if True and default exists, discard all options not in default
        sort = if True and default exists, sort all options to default
        """
        # Load options from file
        error = None
        try:
            self.clear()
            if os.path.exists(self.fname):
                with open(self.fname, "r", encoding="utf-8-sig") as fobj:
                    active_group = None
                    gm1, gm2 = self.groupmarker[0], self.groupmarker[-1]
                    for lineno, line in enumerate(fobj):
                        line = line.strip()
                        if not line or line.startswith(self.annotator):
                            continue
                        elif line.startswith(gm1) and line.endswith(gm2):
                            if self.separator not in line:
                                active_group = line[1:-1].strip()
                        else:
                            try:
                                opt, value = line.split(self.separator, 1)
                                if not opt or opt.startswith(
                                    (self.categorator, gm1)
                                ):
                                    continue  # invalid lines are ignored
                            except Exception:
                                continue

                            if active_group:
                                opt = "{}{}{}".format(
                                    active_group, self.categorator, opt
                                )
                            opt = opt.strip()
                            try:
                                py_value = self.transformer.to_py(value.strip())
                                self[opt] = py_value
                            except json.JSONDecodeError as err:
                                error = err
                                self.__warning(
                                    err,
                                    category="loading",
                                    details="Problem in line {!r} at option "
                                    "{!r}. Set to default.".format(lineno, opt),
                                )

        except Exception as err:
            error = err
            self.__warning(err, category="loading")

        if default:
            # Update to default options
            for opt in default:
                if opt not in self:
                    self[opt] = default[opt]

            # Tidy obsolete options and maybe do also sort
            if tidy:
                self.tidy(default, sort=sort)
            elif sort:
                self.sort(default)

        return error

    def save(self):
        """
        Save the data back to the physical file. It returns `None` or an error
        object if the operation failed.
        """
        error = None
        temp_fname = None
        try:
            # Create the directory if it doesn't exist
            fdir = os.path.dirname(self.fname)
            if fdir and not os.path.exists(fdir):
                os.makedirs(fdir)

            # Save options to file; work with tempfile
            with tempfile.NamedTemporaryFile(
                "w", dir=fdir, encoding="utf-8", delete=False
            ) as fobj:
                temp_fname = fobj.name
                active_group = None
                gm1, gm2 = self.groupmarker[0], self.groupmarker[-1]

                # This sorter is very important for a correct
                # saving/loading process!
                def opt_sorter(key):
                    return self.grouping and self.categorator in key

                fobj.write(self.__get_file_header())
                for opt in sorted(self, key=opt_sorter):
                    if not isinstance(opt, str):
                        raise OptionError("option is not a string")
                    elif opt != opt.strip():
                        raise OptionError("option enclosed in white spaces")
                    elif self.separator in opt:
                        raise OptionError("separator in option")
                    elif opt.startswith(self.annotator):
                        raise OptionError("option starts with annotator")
                    elif opt.startswith(self.categorator):
                        raise OptionError("option starts with categorator")

                    value = self[opt]
                    if self.grouping and self.categorator in opt:
                        # Option grouping ...
                        group, opt = opt.split(self.categorator, 1)
                        if group != active_group:
                            fobj.write("\n")
                            fobj.write("{}{}{}\n".format(gm1, group, gm2))
                            active_group = group

                    if opt.startswith(gm1):
                        raise OptionError("option starts with group marker")

                    json_value = self.transformer.to_json(value)
                    fobj.write(
                        "{opt}{sep}{value}\n".format(
                            opt=opt, sep=self.separator, value=json_value
                        )
                    )

            # Make tempfile a real file
            self.__remove_file(self.fname)
            shutil.move(temp_fname, self.fname)

        except Exception as err:
            error = err
            self.__warning(err, category="saving")
            self.__remove_file(temp_fname)

        return error
