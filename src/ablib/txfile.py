# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Read, write and organize Tebis txf-files.
"""

import ast
import atexit
import copy
import glob
import os
import re
import shelve
import shutil
import tempfile
import time
import urllib.parse

# This buffer holds string portions, that can produce potential errors by
# txf import. If any string from this buffer match in a possible part variable,
# the variable will be ignored as part variable.
# You can additional define a list of strings, that act as a subpath. Then the
# end of the complete variable-path will be check to this subpath for excluding.
# {excluding variable: None or excluding subpath, ...}
EXCLUDE = [
    ("/", None),
    ("Layer", None),
    ("Comment", None),
    ("NcSet", ["Feat"]),
    ("Tool", ["Toolmagazine"]),
    ("Tool", ["Tooltable"]),
]

# Key names that presents a bundled object
BUNDLE = ["ToolSet"]

# Key names that presents a folder object
FOLDER = ["Folder", "TechFolder", "ProgFolder"]

# File and line formatting
ENCODING = "cp1252"
LINEEND = "\n"
KEY_LENGTH = 21
SEPARATOR = "*" + 79 * "-" + LINEEND

# Reg-ex's
FIND_DB = re.compile(" *ExportFileName *: *'(.*)'")
FIND_TYP = re.compile("Tebis (.+?) Exchange Format")
FIND_VALUE = re.compile("'(.*)'")
FIND_NAME_AND_DESC = re.compile("'(.+?)', *'(.*)'")
REPLACE_VARS = re.compile(r"(?<!\$)\$\(([^()]+)\)")

# Sorting (default is in file reading order)
SORT_ALPHA = False

# Tool db template: search the 'database.cnf' of the local Tebis installation
TOOL_DB_AUTO = "auto"
TOOL_DB_SEARCH = os.path.join(
    "Tebis_AG", "Tebis V*", "templates", "database.cnf"
)

# Available close part types
# Info: That can't handle via version string, because version is not a valid
# info to determine part endings. Therfore we must handle that via this id.
CLOSE_PART_TYP_T3_4 = 1  # => "End '"
CLOSE_PART_TYP_T3_5 = 2  # => "End            : 'VALUE'"

# Save tree data temporary in tempfile and not in RAM while reading file(s)
USE_CACHE = False
if USE_CACHE:
    with tempfile.TemporaryFile() as f:
        _db_name = f.name

    _db = shelve.open(_db_name, "n", protocol=-1)
    _id = [0]

    def close_db():
        _db.close()

    atexit.register(close_db)


# ============================================================================ #
# Helper functions


def get_line_format(indent=KEY_LENGTH):
    """Returns a line formatter for key/value pairs with specific indentation"""
    if indent is None:
        indent = KEY_LENGTH
    return "".join(["{:", str(indent), "s}: {}", LINEEND])


def update_header(headerlines, remove_tool_db_info=False):
    """
    Update the date and time in given header lines, if possible.
    remove_tool_db_info = if True, ignores the keys for defining the tool db,
                          shipped with the source txf-files
                          (Tebis Version >= 4.0; TXF-Tool-Version >= 2.3)
    """
    newlines = []
    exp_file_keys = ("ExportFileUUID", "ExportFileName")
    for line in headerlines:
        key, sep, values = line.partition(":")
        if sep:
            skey = key.strip()
            if remove_tool_db_info and skey in exp_file_keys:
                continue
            elif skey == "Date":
                line = "{}{} {}".format(key, sep, time.strftime("%d.%m.%Y"))
            elif skey == "Time":
                line = "{}{} {}".format(key, sep, time.strftime("%H:%M"))

        newlines.append(line)
    return newlines


def get_part_start(obj, lform=None, multi_comment=False):
    """
    Returns a buf of formatted STARTING lines of an object with lineend
    obj = part or folder object
    lform = line formatter
    multi_comment = allow the adding of multiline comments to part start; else
                    join all lines with an vertical bar (|)
    """
    if not lform:
        lform = obj.lformat
    if isinstance(obj, Folder):
        buf = lform.format(obj.typ, "'{}'".format(obj.name))
        if obj.desc:
            for desc in obj.desc.split("\n"):
                typ, values = " Comment", "'{}'".format(desc)
                buf += lform.format(typ, values)
    else:
        if multi_comment:
            buf = ""
            for desc in obj.desc.split("\n"):
                if not buf:
                    typ, values = obj.typ, "'{}', '{}'".format(obj.name, desc)
                else:
                    typ, values = " Comment", "'{}'".format(desc)
                buf += lform.format(typ, values)
        else:
            desc = obj.desc.replace("\n", "|")
            buf = lform.format(obj.typ, "'{}', '{}'".format(obj.name, desc))
    return buf


def get_part_end(obj_or_name, close_part_typ, lform=None):
    """
    Returns a buf of formatted ENDING lines of an object with lineend
    obj_or_name = object or name string
    close_part_typ = one of the close part id CLOSE_PART_TYP_*
    lform = line formatter
    """
    if isinstance(obj_or_name, str):
        name = obj_or_name
        if not lform:
            lform = get_line_format()
    else:
        name = obj_or_name.name
        if not lform:
            lform = obj_or_name.lformat

    if close_part_typ == CLOSE_PART_TYP_T3_4:
        return "End '{}'{}".format(name, LINEEND)
    else:
        return lform.format("End", "'{}'".format(name))


def unquote_url_id(s, encoding=ENCODING):
    """
    Replace "%xx" escapes by their single-character equivalent
    encoding = encoding of the quoted sring; default is cp1252 for txf-files
    """
    return urllib.parse.unquote(s, encoding=encoding)


def quote_url_id(s, encoding=ENCODING):
    """
    Replace special characters in string using the "%xx" escape
    encoding = encoding of the quoted sring; default is cp1252 for txf-files
    """
    return urllib.parse.quote(s, encoding=encoding)


# ============================================================================ #
# Errors


class TxfSectionError(Exception):
    """Raised if a txfreader section can't closed"""

    def __init__(self, key, lineno, start, end):
        super().__init__(
            "Incongruent section: can not close '{}' "
            "at line {}:  '{}' !=  '{}'".format(
                key, lineno, start.rstrip(), end.rstrip()
            )
        )


class TxfLineFormatError(Exception):
    """Raised if txf line format is invalid"""

    def __init__(self, lineno, line):
        super().__init__(
            "Invalid format at line {}: '{}'".format(lineno, line.rstrip())
        )


class ReplaceDataError(Exception):
    """Raised if txf line format is invalid"""

    def __init__(self, lineno, line):
        super().__init__(
            "Invalid format at line {}: '{}'".format(lineno, line.rstrip())
        )


class MissingVersionError(Exception):
    """Raised if txf file has no version information"""

    def __init__(self):
        super().__init__(
            "Missing version information in the header of the txf file!"
        )


class ToolDbMissingError(Exception):
    """Raised if the given tool db template of a txf file doesn't exist"""


class DifferentClosePartTypes(Exception):
    """Raised if txf file has different closing part types"""

    def __init__(self, lineno, line):
        super().__init__(
            "Different closing part types in txffile at line {}: '{}'".format(
                lineno, line.rstrip()
            )
        )


class UpdateChildError(Exception):
    """Raised if a tree object is update with an unequal object typ"""

    def __init__(self, key, objtyp1, objtyp2):
        super().__init__(
            "Can not update key '{}'. Objecttyp '{}' unequal '{}'.".format(
                objtyp1, objtyp2, key
            )
        )


class RenameChildError(Exception):
    """Raised if a tree object can not renamed"""

    def __init__(self, typ, name):
        super().__init__(
            "Can not rename '{}'. Name '{}' already exists!".format(typ, name)
        )


# ============================================================================ #


class BaseData:
    def __init__(self, typ=None, name=None, desc=""):
        """
        Represents the base structure for Part, Folder, Tree, etc. classes.
        typ = the component typ
        name = the component name
        desc = the component description
        """
        self.children = {}

        self.data = []  # list of tuples like (key, value)
        self.typ = typ
        self.name = name
        self.desc = desc

        self.lformat = None
        self.setlineformat(None)

        self.sortid = -1  # default sort index
        if USE_CACHE:
            self.__db_id = _id[0]
            _id[0] += 1

    # ========== #

    def __bool__(self):
        return True

    def __iter__(self):
        return self.iterate(True)

    def __len__(self):
        return len(list(self.iterate(True)))

    # ========== #

    def iterate(self, recursive=False, path=()):
        """
        Iterate over children and returns for each element a tuple
        of (path, child).
        recursive = if True, iterate recursive
        path = prefix for path creation
        """
        for name, child in self.getchilditems():
            childpath = path + (name,)
            yield childpath, child
            if recursive:
                for subpath, subchild in child.iterate(recursive, childpath):
                    yield subpath, subchild

    def update(self, obj):
        """Update from other instance of this object"""
        self.__dict__.update(obj.__dict__)

    # ========== #

    def getdict(self):
        """Return the class dict"""
        return self.__dict__

    def getdata(self):
        """Get all data to this object as a list of tuples like (key, value)"""
        if USE_CACHE:
            if str(self.__db_id) not in _db:
                self.setdata([])
            return _db[str(self.__db_id)]
        else:
            return self.data

    def getdatastr(self):
        """Get all data as string to this object"""
        s = ""
        if USE_CACHE:
            for key, values in self.getdata():
                s += self.lformat.format(key, values)
        else:
            for key, values in self.data:
                s += self.lformat.format(key, values)
        return s

    def getwritedatastr(self):
        """Get data to this object as datastream for writing"""
        s = ""
        if USE_CACHE:
            for key, values in self.getdata():
                s += self.lformat.format(" " + key, values)
        else:
            for key, values in self.data:
                s += self.lformat.format(" " + key, values)
        return s

    def getdatadict(self, lowercase_keys=False):
        """
        Returns the data, that holds vars and values, in an ordered dict.
        Doubled vars gets an ascending id for each new key, like 'var-id'.
        """
        datadict = {}
        for var, value in self.getdata():
            if lowercase_keys:
                var = var.lower()
            # Add an ascending id for doubled vars
            idn = 0
            orgvar = var
            while var in datadict:
                idn += 1
                var = "{}-{}".format(orgvar, idn)
            # Set var to value
            datadict[var] = value

        return datadict

    def appenddata(self, data):
        """Append a new data line (a tuple like (key, value)"""
        if USE_CACHE:
            currentdata = self.getdata()
            self.setdata(currentdata + [data])
        else:
            self.data.append(data)

    def appendcomment(self, desc):
        """Append comment to multiline comment"""
        if self.desc:
            self.desc += LINEEND + desc
        else:
            self.desc = desc

    def setdata(self, data):
        """Set complete data to this object"""
        if USE_CACHE:
            _db[str(self.__db_id)] = data
        else:
            self.data = data

    def setlineformat(self, indent):
        """Set line format for dataline indentation"""
        self.lformat = get_line_format(indent)

    def setsortid(self, idn):
        """Set sort id to object"""
        self.sortid = idn

    def getsortid(self):
        """Returns the sort id of object"""
        return self.sortid

    # ========== #

    def haschildren(self):
        """Returns True if object has children"""
        return bool(self.children)

    def existchild(self, name):
        """Returns True if name exist as child"""
        keyname = name.lower()
        return keyname in self.children

    def deletechild(self, name):
        """Delete child with name"""
        keyname = name.lower()
        return self.children.pop(keyname)

    def setchild(self, name, child, update=True):
        """
        Set a specific child
        name = child name
        child = the child object
        update = if True, update exist child
        """
        keyname = name.lower()
        if self.existchild(keyname):
            if update:
                existchild = self.getchild(keyname)
                if child.__class__ == existchild.__class__:
                    child.updatechildren(existchild)
                    child.name = name  # update name inside too
                    self.children[keyname] = child
                else:
                    raise UpdateChildError(
                        name, child.__class__, existchild.__class__
                    )
        else:
            child.name = name
            if not child.getsortid() + 1:
                # Set sort id automatical, ifdefault
                child.setsortid(len(self.children))
            self.children[keyname] = child
        return self.getchild(keyname)

    def getchild(self, name, default=None):
        """Get child object to name; if doesn't exist return default"""
        keyname = name.lower()
        return self.children.get(keyname, default)

    def updatechildren(self, child):
        """
        Update children form other child object;
        Note: Part and SupPart children will never updated!
        """
        if not isinstance(child, (Part, SubPart)):
            # Update children only if not part or subpart
            self.children.update(child.children)

    def getchildren(self):
        """Returns children of object as list"""
        items = self.children.values()
        if SORT_ALPHA:
            return sorted(items, key=lambda x: x.name)
        return sorted(items, key=lambda x: x.getsortid() + 1 or x.name)

    def getchilditems(self):
        """Returns children items (pair of name and child) of object as list"""
        items = ((c.name, c) for c in self.children.values())
        if SORT_ALPHA:
            return sorted(items, key=lambda x: x[0])
        return sorted(items, key=lambda x: x[1].getsortid() + 1 or x[0])


class SubPart(BaseData):
    def __init__(self, typ=None, name=None, desc=""):
        """
        Represents a subpart object, e.g. tool components
        typ = the component typ
        name = the component name
        desc = the component description
        """
        super().__init__(typ, name, desc)

    def getsubparts(self):
        """Return always a empty list; because SubPart havn't subparts self"""
        return []


class Part(BaseData):
    def __init__(self, typ=None, name=None, desc=""):
        """
        Represents a part object, e.g. a tool, holder, set, etc.
        typ = the component typ
        name = the component name
        desc = the component description
        """
        super().__init__(typ, name, desc)
        self.subparts = []

    def addsubpart(self, subpart):
        """Adds a subpart object to this object"""
        subpart.setsortid(len(self.subparts))  # set sort id automatical
        self.subparts.append(subpart)

    def hassubparts(self):
        """Return True if objects has subparts"""
        return bool(self.subparts)

    def getsubparts(self):
        """Returns all subparts of this object as a list"""
        return sorted(self.subparts, key=lambda x: x.getsortid())

    def appenddata(self, data, subpart=None):
        """
        Append a data line to this object data or to a specific subpart data.
        data = data line; a tuple like (key, value)
        subpart = the subpart name; if a name was given and subpart exists, set
                  new data line to this subpart
        """
        if self.subparts and subpart is not None:
            if USE_CACHE:
                currentdata = self.subparts[subpart].getdata()
                self.subparts[subpart].setdata(currentdata + [data])
            else:
                self.subparts[subpart].data.append(data)
        else:
            if USE_CACHE:
                currentdata = self.getdata()
                self.setdata(currentdata + [data])
            else:
                self.data.append(data)

    def appendcomment(self, desc, subpart=None):
        """
        Append a comment to this object data or to a specific subpart data.
        desc = comment string
        subpart = the subpart name; if a name was given and subpart exists, set
                  a comment to this subpart
        """
        if self.subparts and subpart is not None:
            dataobj = self.subparts[subpart]
        else:
            dataobj = self

        if dataobj.desc:
            dataobj.desc += LINEEND + desc
        else:
            dataobj.desc = desc


class Folder(BaseData):
    def __init__(self, typ="Folder", name=None):
        """
        Represents a folder object.
        typ = the component typ; should normally always be 'Folder'
        name = the component name
        """
        super().__init__(typ, name)


class Tree(BaseData):
    def __init__(self):
        """
        Represents a tree object, a complete txf structure.
        """
        super().__init__()

    # ========== #

    def __get_new_name(self, path, name):
        """
        Returns a new non existing name to the given directory; add
        contingently an index.
        path = the directory path
        name = the initial name; doubled names gets an ascending id
        """
        newpath = path + (name,)
        if self.exist(newpath):
            idn = 0
            while True:
                idn += 1
                testname = path + ("{} ({})".format(name, idn),)
                if not self.exist(testname):
                    newpath = testname
                    break
        return newpath

    def __form_name(self, name, datadict, searchdict, pattern):
        """
        Form a new name to the given pattern and replace variables to
        corresponding values from datadict.
        name = current name of object
        datadict = holds vars and values from object
        searchdict = holds the regular expressions to filter values
        pattern = holds the name construction pattern
        """
        if not pattern:
            return name

        def _var_repl(matchobj):
            pattern = matchobj.group(1).strip() + ",,"
            # Split variable and format and searcher part
            var, form, searcher = [p.strip() for p in pattern.split(",")][:3]
            searcher = searchdict.get(searcher)

            # Modify value with searcher
            value = datadict.get(var, "~")
            if searcher:
                submatch = re.search(searcher, value)
                if submatch:
                    try:
                        # If there is a subgroup called 'target' use it first
                        value = submatch.group("target")
                    except IndexError:
                        value = submatch.group()

            # Replace and form the value
            if form:
                rstrip_zeros = form.endswith("<0")
                if rstrip_zeros:
                    form = form[:-2]

                try:
                    # If elem and format is digitable
                    value = form.format(float(value))
                except Exception:
                    try:
                        # If elem is match with format
                        value = form.format(value)
                    except Exception:
                        # If format is defect or elem is unmatch with elem
                        pass

                # Rstrip zeros from a floating number
                if rstrip_zeros and "." in value:
                    value = value.rstrip("0")
                    if value.endswith("."):
                        value = value[:-1]

            return value

        newname = REPLACE_VARS.sub(_var_repl, pattern)
        return newname.strip()

    # ========== #

    def set(self, path, obj, update=True):
        """set data to path"""
        node = self
        if path:
            for dname in path[:-1]:
                # If dir not exists, set folder
                node = node.setchild(dname, Folder(), False)
            node.setchild(path[-1], obj, update)

    def get(self, path):
        """get data from path"""
        node = self
        for dname in path:
            try:
                node = node.getchild(dname)
            except AttributeError:
                break
        return node

    def getcopy(self, path_or_obj):
        """get a deep data copy from path"""
        if isinstance(path_or_obj, tuple):
            return copy.deepcopy(self.get(path_or_obj))
        else:
            return copy.deepcopy(path_or_obj)

    def pop(self, path):
        """Deletes a path from data object and return it"""
        if path:
            data = self.get(path[:-1])
            return data.deletechild(path[-1])

    def exist(self, path=()):
        """test existence from path"""
        return bool(self.get(path))

    def setnewsortid(self, path):
        """Reset sort id of children in path"""
        data = self.get(path)
        for i, child in enumerate(data.getchildren()):
            child.setsortid(i)

    def rename_parts(self, configp, path=(), log=False):
        """
        Rename function for underlying Part names inside a specific path.
        configp = a ConfigParser object. The structure must be like ...
                  =============
                  [Searcher]
                  name = regular expression ('name' is the name of the searcher
                                             and can be multi-used)

                  [Typ]
                  pattern = string
                  ...
                  =============
        log = ifTrue, prints the result
        """
        searchdict = {}
        for opt in configp.options("Searcher"):
            regex = ast.literal_eval(configp.get("Searcher", opt))
            searchdict[opt] = regex

        for path, child in self.iterate(True, path):
            if isinstance(child, Part):
                dname, name = path[:-1], path[-1]
                datadict = child.getdatadict()

                # Add some vars to datadict
                datadict["typ"] = child.typ
                datadict["name"] = child.name
                datadict["com"] = child.desc

                # Get the pattern according to the typ
                try:
                    pattern = configp.get(child.typ, "pattern")
                except Exception:
                    pattern = ""

                # Form the new name correspond to the pattern
                newname = self.__form_name(name, datadict, searchdict, pattern)
                if name == newname:
                    continue

                # Rename old path to new path name
                newpath = self.__get_new_name(dname, newname)
                self.set(newpath, self.pop(path))
                if log:
                    print("{}: '{}' => '{}'".format(child.typ, name, newname))


# ============================================================================ #


class TxfFile:
    def __init__(self, fname):
        """
        Initialize this class; it can read txf files.
        fname = fname of txf-file
        """
        self.fname = fname

        # Following attributes are initialized at first self.read() call
        self.lib = None  # instance of class Tree()
        self.header = None  # list of lines (without line ends!)
        self.typ = None  # txt type string (e.g. Tool, NcSet, NcJob, ...)
        self.version = None  # txf version string
        self.sepindent = None  # key/value separator

        self.close_part_type = None

    # ========== #

    def __isnewpart(self, key, values, keypath, lineno, line):
        """Returns True if key and values represents the start of an new part"""
        if not key:
            return

        # Avoid creating a new part for variables in exclude-buffer
        for excl, excl_subpath in EXCLUDE:
            if excl in key:
                if excl_subpath is not None:
                    if "/".join(keypath).endswith("/".join(excl_subpath)):
                        return
                else:
                    return

        if values.startswith("'"):
            if values.endswith("'"):
                try:
                    value, desc = self.__extract_value_and_desc(lineno, line)
                    return True
                except TxfLineFormatError:
                    return

    def __is_end_obj(self, keypath, sep, key, values, lineno, line, bundle):
        """
        Check, whether a line finished a specific part. Returns True or False.
        keypath = current key path
        sep = separator of line
        key = key in line
        values = values in line
        lineno = line number of line
        line = the current line
        bundle = the current key, that signed a bundled object
        """
        if key.startswith("End '"):
            if self.close_part_type == CLOSE_PART_TYP_T3_5:
                raise DifferentClosePartTypes(lineno, line)
            self.close_part_type = CLOSE_PART_TYP_T3_4
            return True

        elif sep and key == "End" and values.startswith("'"):
            if bundle is not None:
                value = self.__extract_value(lineno, line)
                if value == bundle:
                    self.close_part_type = CLOSE_PART_TYP_T3_5
                    return True

            else:
                if self.close_part_type == CLOSE_PART_TYP_T3_4:
                    raise DifferentClosePartTypes(lineno, line)
                self.close_part_type = CLOSE_PART_TYP_T3_5
                return True

    def __split_line(self, line):
        """Split the line into specific parts"""
        orgkey, sep, orgvalues = line.partition(":")
        key, values = orgkey.strip(), orgvalues.strip()
        return key, values, orgkey, sep, orgvalues

    def __extract_value(self, lineno, line):
        """
        Extract the value from current line
        lineno = line number of line
        line = the current line
        """
        match = FIND_VALUE.search(line)
        if not match:
            raise TxfLineFormatError(lineno, line)
        return match.group(1)

    def __extract_value_and_desc(self, lineno, line):
        """
        Extract the value and description from current line
        lineno = line number of line
        line = the current line
        """
        match = FIND_NAME_AND_DESC.search(line)
        if not match:
            raise TxfLineFormatError(lineno, line)
        return match.group(1, 2)

    # ========== #

    def iterate(self, recursive=False, path=()):
        """
        Iterate over tree and returns for each element a tuple of (path, child).
        recursive = if True, iterate recursive
        path = prefix for path creation
        """
        return self.lib.get(path).iterate(recursive, path)

    def update(self, obj):
        """Update object dict with other object dict"""
        if isinstance(obj, TxfFile):
            fname = self.fname  # save fname
            self.__dict__.update(obj.__dict__)
            self.fname = fname  # set old fname; be not reseted with update

    def read(self, progressfunc=None):
        """
        Read txf file.
        progressfunc = see self.readfobj for more information
        """
        with open(self.fname, "r", encoding=ENCODING) as fobj:
            self.readfobj(fobj, progressfunc)

    def readfobj(self, fobj, progressfunc=None):
        """
        Read the txf-fileobject and save all parts in a instance from class Tree
        progressfunc = expects a function with one argument
                       calling => progressfunc(buffer length)
        """

        # Set filename new, in case of fobj-name is unequal to initialized fname
        self.fname = fobj.name

        # Variables
        lib = Tree()
        header = []
        sepindent = 0

        folder = None
        pdata = None
        path = []
        keypath = []
        pathindent = 0
        bundle = None
        initvalues = {}  # {path:initial lines, ...}

        # Create lib
        for lineno, line in enumerate(fobj):
            lineno += 1
            progressfunc and progressfunc(len(line))
            key, values, orgkey, sep, orgvalues = self.__split_line(line)

            if not (key or sep or values) or key.startswith("*"):
                pass

            elif self.__is_end_obj(
                keypath, sep, key, values, lineno, line, bundle
            ):
                value = self.__extract_value(lineno, line)
                if bundle is None and [value] != path[-1:]:
                    initvalue = initvalues.get(tuple(path), None)
                    if not initvalue or not initvalue.startswith(value):
                        # Break, when initial value not starts with value
                        raise TxfSectionError(
                            "/".join(keypath), lineno, value, "".join(path[-1:])
                        )

                    if len(path) - 1 == pathindent:
                        # New part initializing can produce a wrong recognized
                        # name and description; correct that here at object
                        # finalizing
                        desc = re.sub(
                            "', *'", "", initvalue[len(value) :], count=1
                        )
                        path[-1] = value
                        pdata.name = value
                        pdata.desc = desc

                if len(path) - 1 == pathindent:
                    # Add part object
                    lib.set(tuple(path), pdata)
                    pdata = None

                elif len(path) == pathindent:
                    # Close folder and reduce path indentation
                    pathindent -= 1
                    folder = None

                path and path.pop()
                keypath and keypath.pop()
                bundle = None

            # Bundling is only allowed, if no other object is activ!
            elif (
                bundle is None
                and not pdata
                and not folder
                and sep
                and key in BUNDLE
            ):
                initvalue = self.__extract_value(lineno, line)
                try:
                    value, desc = self.__extract_value_and_desc(lineno, line)
                except TxfLineFormatError:
                    value, desc = initvalue, ""
                    # Fix a potential(?) bug in txf file
                    if value == "ToolSet-Manager":
                        value = key

                path.append(value)
                keypath.append(key)
                initvalues[tuple(path)] = initvalue

                if not sepindent:
                    sepindent = len(orgkey)

                pdata = Part(key, value, desc)
                pdata.setlineformat(sepindent)
                bundle = value

            elif bundle is None and sep and key in FOLDER:
                initvalue = self.__extract_value(lineno, line)

                if not sepindent:
                    sepindent = len(orgkey)
                path.append(initvalue)  # folder works directly with initvalue
                keypath.append(key)
                initvalues[tuple(path)] = initvalue
                pathindent = len(path)

                # Add folder object
                folder = Folder(key, initvalue)
                folder.setlineformat(len(orgkey))
                lib.set(tuple(path), folder, False)

            elif (
                bundle is None
                and sep
                and self.__isnewpart(key, values, keypath, lineno, line)
            ):
                initvalue = self.__extract_value(lineno, line)
                value, desc = self.__extract_value_and_desc(lineno, line)

                path.append(value)
                keypath.append(key)
                initvalues[tuple(path)] = initvalue

                if not sepindent:
                    sepindent = len(orgkey)

                if not pdata:
                    pdata = Part(key, value, desc)
                    pdata.setlineformat(sepindent)
                else:
                    subpartdata = SubPart(key, value, desc)
                    subpartdata.setlineformat(sepindent)
                    pdata.addsubpart(subpartdata)
            else:
                if (pdata or folder) and key == "Comment":
                    # Workaround due to error in tebis-txf; single quotation
                    # marks ('') are missed in some comment strings
                    if values.startswith("'") and values.endswith("'"):
                        comment = values[1:-1]
                    elif orgvalues.startswith(" "):
                        comment = orgvalues[1:].rstrip("\r\n")
                    else:
                        comment = orgvalues.rstrip("\r\n")

                    if pdata:
                        pdata.appendcomment(comment, -1)
                    else:
                        folder.appendcomment(comment)

                elif pdata:
                    pdata.appenddata((key, values), -1)

                elif folder:
                    folder.appenddata((key, values))

            # Add line to header
            if not path and not lib.haschildren():
                header.append(line.rstrip())

        del initvalues

        # Header optimization: remove trailing comment lines
        while header and header[-1].lstrip().startswith("*-"):
            header.pop()

        # Update class attributes
        self.setheader(header)
        self.lib = lib
        self.sepindent = sepindent

    def write(self, fname=None, progressfunc=None, tool_db=TOOL_DB_AUTO):
        """
        Write this object to the txf file 'self.fname'.

        fname = new txf filename; if given, it replaces 'self.fname'
        progressfunc = see self.writefobj for more information
        tool_db = tool db template: TOOL_DB_AUTO (search the local Tebis
                  installation) or the path of an empty Tebis tool db

        A txf file of type Tool also gets a tool db (same name, '.tool'):
        - the source tool db is copied, if there is one
        - otherwise the template 'tool_db' is copied
        An existing tool db is overwritten, unless it is the source itself.

        Returns the path of the tool db, if it couldn't be written because
        TOOL_DB_AUTO found no template; otherwise None.

        Raises ToolDbMissingError before writing anything, if the template
        path 'tool_db' doesn't exist.
        """
        if self.lib is None:
            return None
        new_fname = fname or self.fname
        old_fname = self.fname if fname else None

        # Check if the dependent tool database should be copied/created
        old_db_fname, db_fname, src_db_fname = None, None, None
        if self.typ == "Tool":
            db_fname = os.path.splitext(new_fname)[0] + ".tool"

            # Detect old database path (from inside txf or from outside)
            old_db_fname = self.get_db_path()
            if not old_db_fname and old_fname:
                old_db_fname = os.path.splitext(old_fname)[0] + ".tool"

            # Check if old database is valid
            if old_db_fname and os.path.exists(old_db_fname):
                if old_db_fname.lower() == db_fname.lower():
                    # Do nothing if db already exists and is equal
                    old_db_fname, db_fname = None, None
            else:
                # Ignore old database; use the template instead
                old_db_fname = None

            # Raises an error before anything is written
            if db_fname:
                src_db_fname = get_tool_db_source(old_db_fname, tool_db)
            if old_db_fname:
                self.update_db_path(db_fname)  # db is copied later

        self.fname = new_fname

        # Write during a tempfile
        try:
            ftemp = None
            dname = os.path.dirname(self.fname)
            with tempfile.NamedTemporaryFile(
                "w", dir=dname, encoding=ENCODING, newline="", delete=False
            ) as fobj:
                ftemp = fobj.name
                self.writefobj(
                    fobj,
                    progressfunc,
                    remove_tool_db_info=(db_fname and not old_db_fname),
                )

            if os.path.exists(self.fname):
                os.remove(self.fname)
            shutil.move(ftemp, self.fname)

        finally:
            if ftemp and os.path.exists(ftemp):
                os.remove(ftemp)

        # Write the extra database; only necessary for tools
        if not db_fname:
            return None
        if not src_db_fname:
            return db_fname
        copy_tool_db(src_db_fname, db_fname)
        return None

    def writefobj(self, fobj, progressfunc=None, remove_tool_db_info=False):
        """
        Write this object to given file object.
        progressfunc = expects a function with one argument
                       calling => progressfunc(increment)
        remove_tool_db_info = see function update_header()
        """
        curdir = ()

        # Write head
        self.update_header(remove_tool_db_info)
        fobj.writelines(self.getheaderstr())
        fobj.writelines(SEPARATOR)

        for path, obj in self.lib:
            progressfunc and progressfunc(1)

            while curdir != path[: len(curdir)]:
                # Write folder end
                fobj.write(
                    self.get_part_end(
                        curdir[-1], get_line_format(self.sepindent)
                    )
                )
                curdir = curdir[:-1]

            if isinstance(obj, Folder):
                # Write folder
                fobj.write(SEPARATOR)
                fobj.write(self.get_part_start(obj))

                # Write folder extended data
                fobj.write(obj.getwritedatastr())

                curdir = path
            else:
                # Write part start
                fobj.write(SEPARATOR)
                fobj.write(self.get_part_start(obj))

                # Write part data
                fobj.write(obj.getwritedatastr())

                for subobj in obj.getsubparts():
                    # Write subpart start
                    fobj.write(SEPARATOR)
                    fobj.write(self.get_part_start(subobj))

                    # Write subpart data
                    fobj.write(subobj.getwritedatastr())

                    # Write subpart end
                    fobj.write(self.get_part_end(subobj))

                # Write part end
                fobj.write(self.get_part_end(obj))

        # Write last folder end
        while curdir:
            fobj.write(
                self.get_part_end(curdir[-1], get_line_format(self.sepindent))
            )
            curdir = curdir[:-1]

    def getheaderstr(self):
        """Returns the current header as string."""
        headerstr = LINEEND.join(self.header)
        if not headerstr.endswith(LINEEND):
            headerstr += LINEEND
        return headerstr

    def update_header(self, remove_tool_db_info=False):
        """
        Update the date and time in the current header.
        remove_tool_db_info = see function update_header()
        """
        self.header = update_header(self.header, remove_tool_db_info)

    def setheader(self, header):
        """
        Set the current header and detect type and version info from it. The
        method can handle a header string or a list of header lines.
        """
        if isinstance(header, str):
            header = header.splitlines()

        # Check and detect version and type info
        typ = ""
        version = None
        for line in header:
            key, values, orgkey, sep, orgvalues = self.__split_line(line)
            if not (key or sep or values):
                continue

            elif not typ and key.startswith("*"):
                match = FIND_TYP.search(line)
                if match:
                    typ = match.group(1).strip()

            elif key == "Version":
                version = values
                break

        if not version:
            raise MissingVersionError()
        self.header, self.typ, self.version = header, typ, version

    def get_db_path(self):
        """Returns the extra database path if it was found, otherwise None"""
        for line in self.header:
            match = FIND_DB.search(line)
            if match:
                return match.group(1)

    def update_db_path(self, path):
        """Updates the extra database path if there is one"""
        for lineno, line in enumerate(self.header):
            match = FIND_DB.search(line)
            if match:
                start, end = match.span(1)
                self.header[lineno] = line[:start] + path + line[end:]
                return

    def get_part_start(self, obj, lform=None):
        """
        Returns a buf of formatted starting lines of an object with lineend
        obj = part or folder object
        lform = line formatter
        """
        multi_comment = self.close_part_type == CLOSE_PART_TYP_T3_5
        return get_part_start(obj, lform, multi_comment)

    def get_part_end(self, obj_or_name, lform=None):
        """
        Returns a buf of formatted ending lines of an object with lineend
        obj_or_name = object or name string
        lform = line formatter
        """
        return get_part_end(obj_or_name, self.close_part_type, lform)


# ============================================================================ #


def copy_tool_db(src_name, dst_name):
    """Copy the tool db (Version >= 2.3) from src to dst"""
    shutil.copy2(src_name, dst_name)


def find_tool_db_template():
    """
    Return the 'templates/database.cnf' of the newest local Tebis installation
    (Windows program files), or None if there is none.
    """
    found = set()
    for var in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(var)
        if root:
            pattern = os.path.join(glob.escape(root), TOOL_DB_SEARCH)
            found.update(glob.glob(pattern))

    def version(path):
        tebis_dir = os.path.basename(os.path.dirname(os.path.dirname(path)))
        return [int(n) for n in re.findall(r"\d+", tebis_dir)]

    return max(found, key=version, default=None)


def get_tool_db_source(source=None, template=TOOL_DB_AUTO):
    """
    Return the file to copy as tool db of a txf file of type Tool: 'source',
    if it exists, otherwise the template.
    source = the tool db of the source txf file, if any
    template = path of an empty Tebis tool db, or TOOL_DB_AUTO (also an empty
               value) to search it with find_tool_db_template(); the result
               is None, if no source and no template is found
    Raises ToolDbMissingError, if the given template path doesn't exist.
    """
    if source and os.path.exists(source):
        return source
    if not template or template == TOOL_DB_AUTO:
        return find_tool_db_template()
    if not os.path.isfile(template):
        raise ToolDbMissingError(
            "Tool db template '{}' not found".format(template)
        )
    return template


def provide_tool_db(db_fname, source=None, template=TOOL_DB_AUTO):
    """
    Write the tool db 'db_fname' of a txf file of type Tool, as a copy of the
    file get_tool_db_source() returns. A source equal to 'db_fname' is kept.
    Returns None, or 'db_fname' if it wasn't written, because no source and
    no template is found.
    Raises ToolDbMissingError, if the given template path doesn't exist.
    """
    src_name = get_tool_db_source(source, template)
    if not src_name:
        return db_fname

    def norm(path):
        return os.path.normcase(os.path.abspath(path))

    if norm(src_name) != norm(db_fname):
        copy_tool_db(src_name, db_fname)
    return None


def missing_tool_db_lines(db_fname, hint):
    """
    Return the warning lines, if the tool db 'db_fname' wasn't written,
    because no template was found.
    hint = how to set the template in the app, e.g. "set it in the options"
    """
    return [
        "Couldn't write the tool db beside the txf file!",
        "-> {}".format(db_fname),
        "-> Tebis needs this addon file to import the tools.",
        "-> No local Tebis installation found as template;",
        "   {}.".format(hint),
    ]
