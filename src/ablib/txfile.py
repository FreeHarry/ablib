"""Read, write and organise Tebis txf files."""

import ast
import atexit
import configparser
import contextlib
import copy
import os
import re
import shelve
import shutil
import tempfile
import time
import urllib.parse
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import IO, Any, cast

from ablib.ospath import StrPath

# This buffer holds string portions, that can produce potential errors by
# txf import. If any string from this buffer match in a possible part variable,
# the variable will be ignored as part variable.
# You can additional define a list of strings, that act as a subpath. Then the
# end of the complete variable-path will be check to this subpath for excluding.
# {excluding variable: None or excluding subpath, ...}
EXCLUDE: list[tuple[str, list[str] | None]] = [
    ("/", None),
    ("Layer", None),
    ("Comment", None),
    ("NcSet", ["Feat"]),
    ("Tool", ["Toolmagazine"]),
    ("Tool", ["Tooltable"]),
]

# Tree path of an object: the names from the root
type TreePath = tuple[str, ...]

# Data line of an object: (key, value)
type DataLine = tuple[str, str]

# Called with the number of lines or characters processed
type ProgressFunc = Callable[[int], object]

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
TOOL_DB_SEARCH = "Tebis_AG/Tebis V*/templates/database.cnf"

# Available close part types
# Info: That can't handle via version string, because version is not a valid
# info to determine part endings. Therefore we must handle that via this id.
CLOSE_PART_TYP_T3_4 = 1  # => "End '"
CLOSE_PART_TYP_T3_5 = 2  # => "End            : 'VALUE'"

# Save tree data temporary in tempfile and not in RAM while reading file(s)
USE_CACHE = False

# Errors of a defective format string or a value that doesn't match it
FORMAT_ERRORS = (AttributeError, LookupError, TypeError, ValueError)
if USE_CACHE:
    with tempfile.TemporaryFile() as f:
        _db_name = f.name

    # Own temporary cache, open for the whole run; closed at exit
    _db = shelve.open(_db_name, "n", protocol=-1)  # noqa: S301, SIM115
    _id = [0]

    def close_db() -> None:
        _db.close()

    atexit.register(close_db)


# ============================================================================ #
# Helper functions


def get_line_format(indent: int | None = KEY_LENGTH) -> str:
    """Return the format string of a key/value line.

    ``indent`` is the width of the key column; `None` uses the default.
    """
    if indent is None:
        indent = KEY_LENGTH
    return "".join(["{:", str(indent), "s}: {}", LINEEND])


def update_header(
    headerlines: Iterable[str], remove_tool_db_info: bool = False
) -> list[str]:
    """Return the header lines with the current date and time.

    ``remove_tool_db_info`` drops the keys that define the tool db shipped with
    the source txf files (Tebis >= 4.0; TXF tool version >= 2.3).
    """
    newlines = []
    exp_file_keys = ("ExportFileUUID", "ExportFileName")
    for line in headerlines:
        key, sep, _values = line.partition(":")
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


def get_part_start(
    obj: "BaseData", lform: str | None = None, multi_comment: bool = False
) -> str:
    """Return the formatted starting lines of an object, with line ends.

    :param obj: Part or folder object.
    :param lform: Line format; `None` uses that of the object.
    :param multi_comment: Add multiline comments to the part start; otherwise
        join all lines with a vertical bar (``|``).
    """
    if not lform:
        lform = obj.lformat
    if isinstance(obj, Folder):
        buf = lform.format(obj.typ, f"'{obj.name}'")
        if obj.desc:
            for desc in obj.desc.split("\n"):
                typ, values = " Comment", f"'{desc}'"
                buf += lform.format(typ, values)
    else:
        if multi_comment:
            buf = ""
            for desc in obj.desc.split("\n"):
                if not buf:
                    typ, values = obj.typ, f"'{obj.name}', '{desc}'"
                else:
                    typ, values = " Comment", f"'{desc}'"
                buf += lform.format(typ, values)
        else:
            desc = obj.desc.replace("\n", "|")
            buf = lform.format(obj.typ, f"'{obj.name}', '{desc}'")
    return buf


def get_part_end(
    obj_or_name: "BaseData | str",
    close_part_typ: int | None,
    lform: str | None = None,
) -> str:
    """Return the formatted ending lines of an object, with line ends.

    :param obj_or_name: Object or name string.
    :param close_part_typ: One of the close part ids ``CLOSE_PART_TYP_*``.
    :param lform: Line format; `None` uses that of the object or the default.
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
        return f"End '{name}'{LINEEND}"
    else:
        return lform.format("End", f"'{name}'")


def unquote_url_id(s: str, encoding: str = ENCODING) -> str:
    """Replace the ``%xx`` escapes by their characters.

    ``encoding`` is that of the escaped characters; cp1252 for txf files.
    """
    return urllib.parse.unquote(s, encoding=encoding)


def quote_url_id(s: str, encoding: str = ENCODING) -> str:
    """Replace special characters by ``%xx`` escapes.

    ``encoding`` is that of the escaped characters; cp1252 for txf files.
    """
    return urllib.parse.quote(s, encoding=encoding)


# ============================================================================ #
# Errors


class TxfSectionError(Exception):
    """Raised if a section of a txf file is closed by a wrong name."""

    def __init__(self, key: str, lineno: int, start: str, end: str) -> None:
        super().__init__(
            f"Incongruent section: can not close '{key}' "
            f"at line {lineno}:  '{start.rstrip()}' !=  '{end.rstrip()}'"
        )


class TxfLineFormatError(Exception):
    """Raised if the format of a txf line is invalid."""

    def __init__(self, lineno: int, line: str) -> None:
        super().__init__(f"Invalid format at line {lineno}: '{line.rstrip()}'")


class ReplaceDataError(Exception):
    """Raised if data can't be replaced because of an invalid line format."""

    def __init__(self, lineno: int, line: str) -> None:
        super().__init__(f"Invalid format at line {lineno}: '{line.rstrip()}'")


class MissingVersionError(Exception):
    """Raised if a txf file has no version information."""

    def __init__(self) -> None:
        super().__init__(
            "Missing version information in the header of the txf file!"
        )


class ToolDbMissingError(Exception):
    """Raised if the given tool db template doesn't exist."""


class DifferentClosePartTypesError(Exception):
    """Raised if a txf file mixes different types of closing lines."""

    def __init__(self, lineno: int, line: str) -> None:
        super().__init__(
            "Different closing part types in txffile at line "
            f"{lineno}: '{line.rstrip()}'"
        )


class UpdateChildError(Exception):
    """Raised if a child is updated with an object of another type."""

    def __init__(self, key: str, objtyp1: type, objtyp2: type) -> None:
        super().__init__(
            f"Can not update key '{key}'. "
            f"Object type '{objtyp1.__name__}' unequal '{objtyp2.__name__}'."
        )


class RenameChildError(Exception):
    """Raised if a child can't be renamed."""

    def __init__(self, typ: str, name: str) -> None:
        super().__init__(
            f"Can not rename '{typ}'. Name '{name}' already exists!"
        )


# ============================================================================ #


class BaseData:
    def __init__(
        self, typ: str | None = None, name: str | None = None, desc: str = ""
    ) -> None:
        """Represent the base structure of parts, folders and trees.

        ``typ``, ``name`` and ``desc`` are the type, name and comment.
        """
        self.children: dict[str, BaseData] = {}

        self.data: list[DataLine] = []
        # None only for the root Tree; every child gets a type and name
        self.typ = cast("str", typ)
        self.name = cast("str", name)
        self.desc = desc

        self.lformat = ""  # set by setlineformat
        self.setlineformat(None)

        self.sortid = -1  # default sort index
        if USE_CACHE:
            self.__db_id = _id[0]
            _id[0] += 1

    # ========== #

    def __bool__(self) -> bool:
        return True

    def __iter__(self) -> Iterator[tuple[TreePath, "BaseData"]]:
        return self.iterate(True)

    def __len__(self) -> int:
        return len(list(self.iterate(True)))

    # ========== #

    def iterate(
        self, recursive: bool = False, prefix: TreePath = ()
    ) -> Iterator[tuple[TreePath, "BaseData"]]:
        """Iterate over the children; yield a (path, child) tuple per element.

        ``recursive`` includes all descendants; ``prefix`` is put in front of
        the yielded paths.
        """
        for name, child in self.getchilditems():
            childpath = (*prefix, name)
            yield childpath, child
            if recursive:
                yield from child.iterate(recursive, childpath)

    def update(self, obj: "BaseData") -> None:
        """Take over all attributes of another object."""
        self.__dict__.update(obj.__dict__)

    # ========== #

    def getdict(self) -> dict[str, Any]:
        """Return the instance attributes; changes affect the object."""
        return self.__dict__

    def getdata(self) -> list[DataLine]:
        """Return the data lines as a list of (key, value) tuples."""
        if USE_CACHE:
            if str(self.__db_id) not in _db:
                self.setdata([])
            return _db[str(self.__db_id)]
        else:
            return self.data

    def getdatastr(self) -> str:
        """Return the data lines as text."""
        s = ""
        if USE_CACHE:
            for key, values in self.getdata():
                s += self.lformat.format(key, values)
        else:
            for key, values in self.data:
                s += self.lformat.format(key, values)
        return s

    def getwritedatastr(self) -> str:
        """Return the data lines as text for writing to a txf file."""
        s = ""
        if USE_CACHE:
            for key, values in self.getdata():
                s += self.lformat.format(" " + key, values)
        else:
            for key, values in self.data:
                s += self.lformat.format(" " + key, values)
        return s

    def getdatadict(self, lowercase_keys: bool = False) -> dict[str, str]:
        """Return the data lines as a dict in their order.

        Repeated keys get an ascending number, like ``key-1``.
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
                var = f"{orgvar}-{idn}"
            # Set var to value
            datadict[var] = value

        return datadict

    def appenddata(self, data: DataLine) -> None:
        """Append a data line, a tuple like (key, value)."""
        if USE_CACHE:
            currentdata = self.getdata()
            self.setdata([*currentdata, data])
        else:
            self.data.append(data)

    def appendcomment(self, desc: str) -> None:
        """Append a line to the comment."""
        if self.desc:
            self.desc += LINEEND + desc
        else:
            self.desc = desc

    def setdata(self, data: list[DataLine]) -> None:
        """Replace all data lines."""
        if USE_CACHE:
            _db[str(self.__db_id)] = data
        else:
            self.data = data

    def setlineformat(self, indent: int | None) -> None:
        """Set the width of the key column; `None` uses the default."""
        self.lformat = get_line_format(indent)

    def setsortid(self, idn: int) -> None:
        """Set the number that defines the order among the siblings."""
        self.sortid = idn

    def getsortid(self) -> int:
        """Return the number that defines the order among the siblings."""
        return self.sortid

    # ========== #

    def haschildren(self) -> bool:
        """Return `True` if the object has children."""
        return bool(self.children)

    def existchild(self, name: str) -> bool:
        """Return `True` if a child has this name, ignoring case."""
        keyname = name.lower()
        return keyname in self.children

    def deletechild(self, name: str) -> "BaseData":
        """Delete the child and return it; the name ignores case."""
        keyname = name.lower()
        return self.children.pop(keyname)

    def setchild(
        self, name: str, child: "BaseData", update: bool = True
    ) -> "BaseData":
        """Add the child under ``name`` and return the child now stored there.

        :param name: Child name; its case is ignored when searching.
        :param child: Child object; it is renamed to ``name``.
        :param update: Replace an existing child, but take over its children;
            otherwise the existing child is kept.
        :raises UpdateChildError: If the child to replace has another type.
        """
        keyname = name.lower()
        if self.existchild(keyname):
            if update:
                existchild = self.getchild(keyname)
                if child.__class__ == existchild.__class__:
                    child.updatechildren(existchild)
                    child.name = name  # update name inside too
                    if child.getsortid() == -1:
                        # Keep the place, if default
                        child.setsortid(existchild.getsortid())
                    self.children[keyname] = child
                else:
                    raise UpdateChildError(
                        name, child.__class__, existchild.__class__
                    )
        else:
            child.name = name
            if not child.getsortid() + 1:
                # Set sort id automatically, if default
                child.setsortid(len(self.children))
            self.children[keyname] = child
        return self.children[keyname]

    def getchild[T](
        self, name: str, default: T | None = None
    ) -> "BaseData | T | None":
        """Return the child with this name, ignoring case, or ``default``."""
        keyname = name.lower()
        return self.children.get(keyname, default)

    def updatechildren(self, child: "BaseData") -> None:
        """Take over the children of another object.

        Those of a :class:`Part` or :class:`SubPart` are never taken over.
        """
        if not isinstance(child, (Part, SubPart)):
            # Update children only if not part or subpart
            self.children.update(child.children)

    def getchildren(self) -> list["BaseData"]:
        """Return the sorted list of children."""
        items = self.children.values()
        if SORT_ALPHA:
            return sorted(items, key=lambda x: x.name)
        return sorted(items, key=lambda x: x.getsortid() + 1 or x.name)

    def getchilditems(self) -> list[tuple[str, "BaseData"]]:
        """Return the sorted list of (name, child) tuples."""
        items = ((c.name, c) for c in self.children.values())
        if SORT_ALPHA:
            return sorted(items, key=lambda x: x[0])
        return sorted(items, key=lambda x: x[1].getsortid() + 1 or x[0])


class SubPart(BaseData):
    def __init__(
        self, typ: str | None = None, name: str | None = None, desc: str = ""
    ) -> None:
        """Represent a subpart, e.g. a tool component.

        For the arguments see :class:`BaseData`.
        """
        super().__init__(typ, name, desc)

    def getsubparts(self) -> list["SubPart"]:
        """Return an empty list; a subpart has no subparts itself."""
        return []


class Part(BaseData):
    def __init__(
        self, typ: str | None = None, name: str | None = None, desc: str = ""
    ) -> None:
        """Represent a part, e.g. a tool, holder or set.

        For the arguments see :class:`BaseData`.
        """
        super().__init__(typ, name, desc)
        self.subparts: list[SubPart] = []

    def addsubpart(self, subpart: SubPart) -> None:
        """Add a subpart."""
        subpart.setsortid(len(self.subparts))  # set sort id automatically
        self.subparts.append(subpart)

    def hassubparts(self) -> bool:
        """Return `True` if the part has subparts."""
        return bool(self.subparts)

    def getsubparts(self) -> list[SubPart]:
        """Return the subparts."""
        return sorted(self.subparts, key=lambda x: x.getsortid())

    def appenddata(self, data: DataLine, subpart: int | None = None) -> None:
        """Append a data line, a tuple like (key, value).

        ``subpart`` is the index of the subpart that gets the line; it is
        ignored if the part has no subparts.
        """
        if self.subparts and subpart is not None:
            if USE_CACHE:
                currentdata = self.subparts[subpart].getdata()
                self.subparts[subpart].setdata([*currentdata, data])
            else:
                self.subparts[subpart].data.append(data)
        else:
            if USE_CACHE:
                currentdata = self.getdata()
                self.setdata([*currentdata, data])
            else:
                self.data.append(data)

    def appendcomment(self, desc: str, subpart: int | None = None) -> None:
        """Append a line to the comment.

        ``subpart`` is the index of the subpart that gets the comment; it is
        ignored if the part has no subparts.
        """
        dataobj: BaseData
        if self.subparts and subpart is not None:
            dataobj = self.subparts[subpart]
        else:
            dataobj = self

        if dataobj.desc:
            dataobj.desc += LINEEND + desc
        else:
            dataobj.desc = desc


class Folder(BaseData):
    def __init__(self, typ: str = "Folder", name: str | None = None) -> None:
        """Represent a folder; ``typ`` is normally always "Folder"."""
        super().__init__(typ, name)


class Tree(BaseData):
    def __init__(self) -> None:
        """Represent the complete structure of a txf file."""
        super().__init__()

    # ========== #

    def __get_new_name(self, path: TreePath, name: str) -> TreePath:
        """Return a path for ``name`` that doesn't exist in the folder yet.

        An existing name gets an ascending number.
        """
        newpath = (*path, name)
        if self.exist(newpath):
            idn = 0
            while True:
                idn += 1
                testname = (*path, f"{name} ({idn})")
                if not self.exist(testname):
                    newpath = testname
                    break
        return newpath

    def __form_name(
        self,
        name: str,
        datadict: dict[str, str],
        searchdict: dict[str, str],
        pattern: str,
    ) -> str:
        """Form a new name from the pattern, with variables from datadict.

        :param name: Current name, returned if the pattern is empty.
        :param datadict: Variables of the object with their values.
        :param searchdict: Regular expressions by name, to filter values.
        :param pattern: Pattern of the new name.
        """
        if not pattern:
            return name

        def _var_repl(matchobj: re.Match[str]) -> str:
            pattern = matchobj.group(1).strip() + ",,"
            # Split variable and format and searcher part
            var, form, searchname = [p.strip() for p in pattern.split(",")][:3]
            searcher = searchdict.get(searchname)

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
                except FORMAT_ERRORS:
                    # Keep the value if the format is defective or doesn't
                    # match the elem
                    with contextlib.suppress(*FORMAT_ERRORS):
                        # If elem is match with format
                        value = form.format(value)

                # Rstrip zeros from a floating number
                if rstrip_zeros and "." in value:
                    value = value.rstrip("0")
                    if value.endswith("."):
                        value = value[:-1]

            return value

        newname = REPLACE_VARS.sub(_var_repl, pattern)
        return newname.strip()

    # ========== #

    def set(self, path: TreePath, obj: BaseData, update: bool = True) -> None:
        """Set the object at the path; missing folders are created.

        For ``update`` see :meth:`BaseData.setchild`.
        """
        node: BaseData = self
        if path:
            for dname in path[:-1]:
                # If dir not exists, set folder
                node = node.setchild(dname, Folder(), False)
            node.setchild(path[-1], obj, update)

    def get(self, path: Iterable[str]) -> BaseData | None:
        """Return the object at the path, or `None` if missing."""
        node: BaseData | None = self
        for dname in path:
            try:
                # A missing child is None; its getchild ends the search
                node = node.getchild(dname)  # ty: ignore[missing-union-attribute]
            except AttributeError:
                break
        return node

    def getcopy(self, path_or_obj: TreePath | BaseData) -> BaseData | None:
        """Return a deep copy of an object or of the one at a path."""
        if isinstance(path_or_obj, tuple):
            return copy.deepcopy(self.get(path_or_obj))
        else:
            return copy.deepcopy(path_or_obj)

    def pop(self, path: TreePath) -> BaseData | None:
        """Remove the object at the path and return it.

        An empty path removes nothing and returns `None`.
        """
        if path:
            data = self.get(path[:-1])
            # A missing parent raises the AttributeError of None
            return data.deletechild(path[-1])  # ty: ignore[missing-union-attribute]
        return None

    def exist(self, path: Iterable[str] = ()) -> bool:
        """Return `True` if the path exists."""
        return bool(self.get(path))

    def setnewsortid(self, path: Iterable[str]) -> None:
        """Renumber the children of the path in their current order."""
        data = self.get(path)
        # A missing path raises the AttributeError of None
        for i, child in enumerate(data.getchildren()):  # ty: ignore[missing-union-attribute]
            child.setsortid(i)

    def rename_parts(
        self,
        configp: configparser.ConfigParser,
        path: TreePath = (),
        log: bool = False,
    ) -> None:
        """Rename the parts below a path by the patterns of their types.

        :param configp: Configuration structured as below.
        :param path: Path of the parts; empty for all.
        :param log: Print the renamed parts.
        :raises KeyError: If the path doesn't exist.

        The option :code:`name` stands for any number of named expressions,
        usable in the patterns; :code:`Typ` stands for a part type::

            [Searcher]
            name = regular expression

            [Typ]
            pattern = string
        """
        start = self.get(path)
        if start is None:
            raise KeyError(path)

        searchdict = {}
        for opt in configp.options("Searcher"):
            regex = ast.literal_eval(configp.get("Searcher", opt))
            searchdict[opt] = regex

        for subpath, child in start.iterate(True, prefix=path):
            if isinstance(child, Part):
                dname, name = subpath[:-1], subpath[-1]
                datadict = child.getdatadict()

                # Add some vars to datadict
                datadict["typ"] = child.typ
                datadict["name"] = child.name
                datadict["com"] = child.desc

                # Get the pattern according to the typ
                try:
                    pattern = configp.get(child.typ, "pattern")
                except configparser.Error:
                    pattern = ""

                # Form the new name correspond to the pattern
                newname = self.__form_name(name, datadict, searchdict, pattern)
                if name == newname:
                    continue

                # Rename old path to new path name
                # The part must not block its own new name, so remove it first
                self.pop(subpath)
                newpath = self.__get_new_name(dname, newname)
                self.set(newpath, child)
                if log:
                    print(f"{child.typ}: '{name}' => '{newpath[-1]}'")


# ============================================================================ #


class TxfFile:
    def __init__(self, fname: StrPath) -> None:
        """Read and write the txf file ``fname``."""
        self.fname = fname

        # Following attributes are initialized at first self.read() call
        self.lib: Any = None  # instance of class Tree()
        self.header: Any = None  # list of lines (without line ends!)
        # txt type string (e.g. Tool, NcSet, NcJob, ...)
        self.typ: str | None = None
        self.version: str | None = None  # txf version string
        self.sepindent: int | None = None  # key/value separator

        self.close_part_type: int | None = None

    # ========== #

    def __isnewpart(
        self,
        key: str,
        values: str,
        keypath: list[str],
        lineno: int,
        line: str,
    ) -> bool | None:
        """Return `True` if key and values represent the start of a new part."""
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

        if values.startswith("'") and values.endswith("'"):
            try:
                _value, _desc = self.__extract_value_and_desc(lineno, line)
                return True
            except TxfLineFormatError:
                return

    def __is_end_obj(
        self,
        keypath: list[str],
        sep: str,
        key: str,
        values: str,
        lineno: int,
        line: str,
        bundle: str | None,
    ) -> bool | None:
        """Return `True` if the line closes an object.

        :param keypath: Current key path.
        :param sep: Separator of the line.
        :param key: Key in the line.
        :param values: Values in the line.
        :param lineno: Line number of the line.
        :param line: Current line.
        :param bundle: Current key that marks a bundled object.
        :raises DifferentClosePartTypesError: If the file mixes closing types.
        """
        if key.startswith("End '"):
            if self.close_part_type == CLOSE_PART_TYP_T3_5:
                raise DifferentClosePartTypesError(lineno, line)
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
                    raise DifferentClosePartTypesError(lineno, line)
                self.close_part_type = CLOSE_PART_TYP_T3_5
                return True

    def __split_line(self, line: str) -> tuple[str, str, str, str, str]:
        """Return (key, values, original key, separator, original values)."""
        orgkey, sep, orgvalues = line.partition(":")
        key, values = orgkey.strip(), orgvalues.strip()
        return key, values, orgkey, sep, orgvalues

    def __extract_value(self, lineno: int, line: str) -> str:
        """Return the value of the line.

        Raise :exc:`TxfLineFormatError` if it has none.
        """
        match = FIND_VALUE.search(line)
        if not match:
            raise TxfLineFormatError(lineno, line)
        return match.group(1)

    def __extract_value_and_desc(
        self, lineno: int, line: str
    ) -> tuple[str, str]:
        """Return the value and the description of the line.

        Raise :exc:`TxfLineFormatError` if they are missing.
        """
        match = FIND_NAME_AND_DESC.search(line)
        if not match:
            raise TxfLineFormatError(lineno, line)
        return cast("tuple[str, str]", match.group(1, 2))

    # ========== #

    def iterate(
        self, recursive: bool = False, path: TreePath = ()
    ) -> Iterator[tuple[TreePath, BaseData]]:
        """Iterate over the tree; yield a (path, child) tuple per element.

        ``recursive`` includes all descendants; ``path`` is the folder to start
        at.
        """
        return self.lib.get(path).iterate(recursive, prefix=path)

    def update(self, obj: object) -> None:
        """Take over everything of another :class:`TxfFile` but its file name.

        Other objects are ignored.
        """
        if isinstance(obj, TxfFile):
            fname = self.fname  # save fname
            self.__dict__.update(obj.__dict__)
            self.fname = fname  # set old fname; not reset by update

    def read(self, progressfunc: ProgressFunc | None = None) -> None:
        """Read the txf file; for ``progressfunc`` see :meth:`readfobj`."""
        with self.fname.open(encoding=ENCODING) as fobj:
            self.readfobj(fobj, progressfunc)

    def readfobj(
        self, fobj: IO[str], progressfunc: ProgressFunc | None = None
    ) -> None:
        """Read the header and the parts from an open txf file.

        The name of the file object becomes the file name. ``progressfunc`` is
        called with the length of each line. Raise :exc:`TxfSectionError` if a
        section is closed by a wrong name.
        """
        # Set filename new, in case of fobj-name is unequal to initialized fname
        self.fname = fobj.name

        # Variables
        lib = Tree()
        header: list[str] = []
        sepindent = 0

        folder: Folder | None = None
        pdata: Part | None = None
        path: list[str] = []
        keypath: list[str] = []
        pathindent = 0
        bundle: str | None = None
        initvalues: dict[TreePath, str] = {}  # {path:initial lines, ...}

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
                    initvalue = initvalues.get(tuple(path))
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
                        # The part line set pdata before its end line
                        pdata.name = value  # ty: ignore[invalid-assignment]
                        pdata.desc = desc  # ty: ignore[invalid-assignment]

                if len(path) - 1 == pathindent:
                    # Add part object
                    # The part line set pdata before its end line
                    lib.set(tuple(path), cast("Part", pdata))
                    pdata = None

                elif len(path) == pathindent:
                    # Close folder and reduce path indentation
                    pathindent -= 1
                    folder = None

                path and path.pop()
                keypath and keypath.pop()
                bundle = None

            # Bundling is only allowed, if no other object is active!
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
                        # Set, as checked above with 'pdata or folder'
                        folder.appendcomment(comment)  # ty: ignore[missing-union-attribute]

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

    def write(
        self,
        fname: StrPath | None = None,
        progressfunc: ProgressFunc | None = None,
        tool_db: StrPath = TOOL_DB_AUTO,
    ) -> Path | None:
        """Write the txf file.

        A txf file of type Tool also gets a tool db (same name, ``.tool``): a
        copy of the source tool db, if there is one, else of the template
        ``tool_db``. An existing tool db is overwritten, unless it is the
        source.

        :param fname: New file name; if given, it replaces :attr:`fname`.
        :param progressfunc: See :meth:`writefobj`.
        :param tool_db: Tool db template: :data:`TOOL_DB_AUTO` (search the local
            Tebis installation) or the path of an empty Tebis tool db.
        :return: Path of the tool db, if it couldn't be written because
            :data:`TOOL_DB_AUTO` found no template; otherwise `None`.
        :raises ToolDbMissingError: Before writing anything, if the template
            path ``tool_db`` doesn't exist.
        """
        if self.lib is None:
            return None
        new_fname = Path(fname) if fname else self.fname
        old_fname = self.fname if fname else None

        # Check if the dependent tool database should be copied/created
        old_db_fname, db_fname, src_db_fname = None, None, None
        if self.typ == "Tool":
            db_fname = new_fname.with_suffix(".tool")

            # Detect old database path (from inside txf or from outside)
            old_db_fname = self.get_db_path()
            if not old_db_fname and old_fname:
                old_db_fname = old_fname.with_suffix(".tool")

            # Check if old database is valid
            if old_db_fname and old_db_fname.exists():
                # Tebis runs on Windows: names differing in case are equal
                if str(old_db_fname).lower() == str(db_fname).lower():
                    # Do nothing if db already exists and is equal
                    old_db_fname, db_fname = None, None
            else:
                # Ignore old database; use the template instead
                old_db_fname = None

            # Raises an error before anything is written
            if db_fname:
                src_db_fname = get_tool_db_source(old_db_fname, tool_db)
            if old_db_fname and db_fname:
                self.update_db_path(db_fname)  # db is copied later

        self.fname = new_fname

        # Write during a tempfile
        try:
            ftemp = None
            with tempfile.NamedTemporaryFile(
                "w",
                dir=self.fname.parent,
                encoding=ENCODING,
                newline="",
                delete=False,
            ) as fobj:
                ftemp = Path(fobj.name)
                self.writefobj(
                    fobj,
                    progressfunc,
                    remove_tool_db_info=bool(db_fname and not old_db_fname),
                )

            self.fname.unlink(missing_ok=True)
            shutil.move(ftemp, self.fname)

        finally:
            if ftemp:
                ftemp.unlink(missing_ok=True)

        # Write the extra database; only necessary for tools
        if not db_fname:
            return None
        if not src_db_fname:
            return db_fname
        copy_tool_db(src_db_fname, db_fname)
        return None

    def writefobj(
        self,
        fobj: IO[str],
        progressfunc: ProgressFunc | None = None,
        remove_tool_db_info: bool = False,
    ) -> None:
        """Write the header and the parts to an open file.

        ``progressfunc`` is called with 1 for each written object. For
        ``remove_tool_db_info`` see :meth:`update_header`.
        """
        curdir: TreePath = ()

        # Write head
        self.update_header(remove_tool_db_info)
        fobj.writelines(self.getheaderstr())
        fobj.writelines(SEPARATOR)

        for path, obj in self.lib:
            progressfunc and progressfunc(1)

            while curdir != path[: len(curdir)]:
                # Write folder end; an empty curdir always equals the slice
                fobj.write(
                    self.get_part_end(
                        curdir[-1],  # ty: ignore[index-out-of-bounds]
                        get_line_format(self.sepindent),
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

    def getheaderstr(self) -> str:
        """Return the header as string."""
        headerstr = LINEEND.join(self.header)
        if not headerstr.endswith(LINEEND):
            headerstr += LINEEND
        return headerstr

    def update_header(self, remove_tool_db_info: bool = False) -> None:
        """Update the date and time in the header.

        For ``remove_tool_db_info`` see :func:`ablib.txfile.update_header`.
        """
        self.header = update_header(self.header, remove_tool_db_info)

    def setheader(self, header: str | list[str]) -> None:
        """Set the header and detect its type and version.

        Raise :exc:`MissingVersionError` if no version is found.
        """
        if isinstance(header, str):
            header = header.splitlines()

        # Check and detect version and type info
        typ = ""
        version = None
        for line in header:
            key, values, _orgkey, sep, _orgvalues = self.__split_line(line)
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

    def get_db_path(self) -> Path | None:
        """Return the extra database path of the header, or `None`."""
        for line in self.header:
            match = FIND_DB.search(line)
            if match:
                return Path(match.group(1)) if match.group(1) else None
        return None

    def update_db_path(self, path: StrPath) -> None:
        """Replace the extra database path in the header, if there is one."""
        for lineno, line in enumerate(self.header):
            match = FIND_DB.search(line)
            if match:
                start, end = match.span(1)
                self.header[lineno] = line[:start] + str(path) + line[end:]
                return

    # ========== #

    @property
    def fname(self) -> Path:
        """Return the path of the txf file."""
        return self._fname

    @fname.setter
    def fname(self, value: StrPath) -> None:
        self._fname = Path(value)

    def get_part_start(self, obj: BaseData, lform: str | None = None) -> str:
        """Return the starting lines of an object.

        See :func:`ablib.txfile.get_part_start`.
        """
        multi_comment = self.close_part_type == CLOSE_PART_TYP_T3_5
        return get_part_start(obj, lform, multi_comment)

    def get_part_end(
        self, obj_or_name: BaseData | str, lform: str | None = None
    ) -> str:
        """Return the ending lines of an object.

        See :func:`ablib.txfile.get_part_end`.
        """
        return get_part_end(obj_or_name, self.close_part_type, lform)


# ============================================================================ #


def copy_tool_db(src_name: StrPath, dst_name: StrPath) -> None:
    """Copy a tool db (version >= 2.3)."""
    shutil.copy2(src_name, dst_name)


def find_tool_db_template() -> Path | None:
    """Return the tool db template of the newest local Tebis installation.

    It is the file ``templates/database.cnf`` within the Windows program files;
    `None` if there is none.
    """
    found: set[Path] = set()
    for var in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(var)
        if root:
            found.update(Path(root).glob(TOOL_DB_SEARCH))

    def version(path: Path) -> list[int]:
        tebis_dir = path.parents[1].name
        return [int(n) for n in re.findall(r"\d+", tebis_dir)]

    return max(found, key=version, default=None)


def get_tool_db_source(
    source: StrPath | None = None, template: StrPath = TOOL_DB_AUTO
) -> Path | None:
    """Return the file to copy as tool db: ``source`` if existing, or template.

    :param source: Tool db of the source txf file, if any.
    :param template: Path of an empty Tebis tool db, or :data:`TOOL_DB_AUTO`
        (also an empty value) to search it with :func:`find_tool_db_template`.
    :return: The file, or `None` if no source and no template is found.
    :raises ToolDbMissingError: If the given template path doesn't exist.
    """
    if source and Path(source).exists():
        return Path(source)
    if not template or template == TOOL_DB_AUTO:
        return find_tool_db_template()
    if not Path(template).is_file():
        raise ToolDbMissingError(f"Tool db template '{template}' not found")
    return Path(template)


def provide_tool_db(
    db_fname: StrPath,
    source: StrPath | None = None,
    template: StrPath = TOOL_DB_AUTO,
) -> Path | None:
    """Write the tool db ``db_fname`` as a copy of :func:`get_tool_db_source`.

    A source equal to ``db_fname`` is kept. Return ``db_fname`` if it wasn't
    written because no source and no template is found, else `None`. Raise
    :exc:`ToolDbMissingError` if the given template path doesn't exist.
    """
    db_fname = Path(db_fname)
    src_name = get_tool_db_source(source, template)
    if not src_name:
        return db_fname
    # On Windows Path compares ignoring case
    if src_name.resolve() != db_fname.resolve():
        copy_tool_db(src_name, db_fname)
    return None


def missing_tool_db_lines(db_fname: StrPath, hint: str) -> list[str]:
    """Return the warning lines for a tool db missing for lack of a template.

    ``hint`` tells how to set the template in the app, e.g. "set it in the
    options".
    """
    return [
        "Couldn't write the tool db beside the txf file!",
        f"-> {db_fname}",
        "-> Tebis needs this addon file to import the tools.",
        "-> No local Tebis installation found as template;",
        f"   {hint}.",
    ]
