# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
A collection of various more or less useful global functions and classes.
"""

import argparse
import ast
import builtins
import configparser
import datetime
import hashlib
import re
import string
import time
from pathlib import Path

CFGFILE_ENCODING = "utf-8"
WIN_ENCODING = "cp1252"

# ============================================================================ #


def _(s):
    """
    Initialize gettext translation dynamically. It will use an installed
    translation service properly, even if a module is loaded before it.
    As long as there is no active service the string is returned unchanged.
    """
    return builtins.__dict__.get("_", str)(s)


# ============================================================================ #


def timeit_decorator(func):
    """
    This decorator provides a simple way to time a function.

    You can use it like ...::

        @ablib.etc.timeit_decorator
        def test_func():
            [...]
    """

    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        runtime = time.perf_counter() - start
        print("{:2.10f}".format(runtime))
        return result

    return wrapper


# ============================================================================ #
# Bind arguments to a function now and call it later, e.g. as wx event handler.
# In functional programming this is partial application (related to currying).
# They differ in the position of the bound arguments and whether the calling
# arguments are passed at all.


def rfunc(function, *args, **kwargs):
    """
    Bind ``args`` on the right: ``function(*call_args, *args, **kwargs |
    call_kwargs)``; calling kwargs win.

    E.g. a wx handler with trailing extras::

        self.Bind(wx.EVT_MENU, rfunc(self.on_open, 3), item)  # on_open(evt, 3)
    """

    def execute(*rest, **kwrest):
        combi = dict(kwargs)
        combi.update(kwrest)
        return function(*rest + args, **combi)

    return execute


def lfunc(function, *args, **kwargs):
    """
    Bind ``args`` on the left: ``function(*args, *call_args, **kwargs |
    call_kwargs)``; calling kwargs win.

    E.g. a wx handler with leading extras::

        self.Bind(wx.EVT_MENU, lfunc(self.on_open, 3), item)  # on_open(3, evt)
    """

    def execute(*rest, **kwrest):
        combi = dict(kwargs)
        combi.update(kwrest)
        return function(*args + rest, **combi)

    return execute


def ffunc(function, *args, **kwargs):
    """
    Freeze the call: ``function(*args, **kwargs)``; calling arguments are
    ignored.

    E.g. a wx handler without event::

        self.Bind(wx.EVT_MENU, ffunc(self.on_open, 3), item)  # on_open(3)
    """

    def execute(*rest, **kwrest):
        return function(*args, **kwargs)

    return execute


# ============================================================================ #


class ProcessBreak(Exception):
    """Raise it to break a running process, e.g. on user termination"""


# ============================================================================ #


def insert_hash(s, index="", form="_{h}", inp=None):
    """
    Return the given string combined with a md5 hash built from itself or from
    the given input value.
    s = the string
    index = can be a positive/negative digit or a character. If it is a
            character it will search from right to left.
    form = a format definition for the computed hash value.
    inp = the input value for building the hash. If None the hash is built
          from the string itself.
    """
    inpvalue = inp.encode() if inp is not None else s.encode()
    hashvalue = hashlib.md5(inpvalue).hexdigest()
    if isinstance(index, str):
        index = s.rfind(index)
        if index == -1:
            index = len(s)
    return s[:index] + form.format(h=hashvalue) + s[index:]


def bracespan(s, braces="()", checker=(lambda pos: True)):
    """
    Find the first founded span (start, end) inside braces and returns it.
    s = the string
    braces = the start and end brace
    checker = a function, which will called, at every brace position.
              The function gets one argument, the current index. If it returns
              'False' the current brace will ignored, else not.
              Default checker returns always 'True'.
    """
    start = None
    depth = 0
    for pos, char in enumerate(s):
        if char == braces[0]:
            if checker(pos):
                if start is None:
                    start = pos
                depth += 1
        elif char == braces[1]:
            if checker(pos):
                depth -= 1
                if not depth:
                    return start + 1, pos
    return 0, 0


def splitcsv(s, delmiter=";", quotechar='"', fillchars=" "):
    """
    Split a line in csv-format, and returns a value list
    s = the line as string
    delmiter = a one-character string used to separate fields; defaults is ','
    quotechar = a one-character string used to quote fields containing special
                characters; defaults is '"'
    fillchars = leading and trailing characters, that should be removed.
                defaults is ' '
    """
    pattern = "[{}][{}]*[{}]".format(quotechar, fillchars, delmiter)
    values = []
    s += delmiter
    while s:
        s = s.lstrip(fillchars)
        if s.startswith(quotechar):
            value, s = re.split(pattern, s[1:], maxsplit=1)
            values.append(value)
        else:
            value, s = (s).split(delmiter, 1)
            values.append(value.rstrip(fillchars))
    return values


def save_eval(expr_str, is_raw=False):
    """
    Safely evaluate an expression string containing a Python literal or
    container display. If ``is_raw`` is `False` casting it as a raw string. It
    uses internally `ast.literal_eval`.
    """
    if not is_raw:
        expr_str = expr_str.encode("unicode-escape").decode()
    return ast.literal_eval(expr_str)


def getweekdays(y, w):
    """
    Returns a list with timetuple's (like time.struct_time), for
    every day of the specified week.
    y = year
    w = week
    """
    weekdays = []
    for day in range(-15, 15, 1):
        day = datetime.date(y, 1, 1) + datetime.timedelta(w * 7 + day)
        if day.isocalendar()[1] == w or weekdays and len(weekdays) < 7:
            weekdays.append(day.timetuple())
            if len(weekdays) == 7:
                break
    return weekdays


def dec2lat(number):
    """
    Convert latin strings to decimal numbers and reverse.
    If gets a number, convert from decimal number to latin string and
    if a string convert from latin string to decimal number.
    number = The latin or decimal number
    """
    number = str(number)
    if number != "" and number.isalpha() == 1:
        number = number.upper()
        lat = [
            "CM",
            "M",
            "CD",
            "D",
            "XC",
            "C",
            "XL",
            "L",
            "IX",
            "X",
            "IV",
            "V",
            "I",
        ]
        dez = [900, 1000, 400, 500, 90, 100, 40, 50, 9, 10, 4, 5, 1]
        convertnumber = 0
        for l_char, d_num in zip(lat, dez):
            convertnumber += number.count(l_char) * d_num
            number = number.replace(l_char, "")
        if number == "" and int(convertnumber) < 5000:
            return int(convertnumber)
        else:
            raise ValueError("Calculation not possible")

    elif (
        number != ""
        and number.isdigit() == 1
        and int(number) < 5000
        and int(number) > 0
    ):
        lat = [
            "M",
            "CM",
            "D",
            "CD",
            "C",
            "XC",
            "L",
            "XL",
            "X",
            "IX",
            "V",
            "IV",
            "I",
        ]
        dez = [1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1]
        convertnumber = ""
        for i in range(100):
            for l_char, d_num in zip(lat, dez):
                if int(number) - d_num >= 0:
                    number = int(number) - d_num
                    convertnumber += l_char
                    break
            if number == 0:
                break
        convertnumber = str(convertnumber)
        return convertnumber

    raise ValueError("Conversion not possible")


def encode_number(
    number,
    basetable=string.ascii_lowercase,
    length=None,
    negative_number_sign="-",
):
    """
    Encodes the ``number`` according the given ``basetable`` and return its
    code representation with the given ``length``.
    """
    if negative_number_sign in basetable:
        raise ValueError("negative number sign may not be in basetable")
    elif len(basetable) < 2:
        raise ArithmeticError("basetable must be minimum two chars long")

    op = number < 0 and negative_number_sign or ""
    codestr = ""
    while number:
        number, mod = divmod(abs(number), len(basetable))
        codestr = basetable[mod] + codestr
    return op + codestr.rjust(length or 1, basetable[0])


def decode_number(
    codestr, basetable=string.ascii_lowercase, negative_number_sign="-"
):
    """
    Decodes the ``codestr`` according the given ``basetable`` and return its
    equivalent number.
    """
    if negative_number_sign in basetable:
        raise ValueError("negative number sign may not be in basetable")
    elif len(basetable) < 2:
        raise ArithmeticError("basetable must be minimum two chars long")

    op = not codestr.startswith("-")
    codestr = codestr.lstrip("-" + basetable[0])
    number = 0
    while codestr:
        number += basetable.index(codestr[0]) * (
            len(basetable) ** (len(codestr) - 1)
        )
        codestr = codestr[1:]
    return op and number or -number


def escape_replstr(replstr):
    """
    Do escaping backslashes in the given replacement string but preserve
    containing group definitions like \\g<number> or \\g<name>. Other group
    definitions like \1 can't be used and will be ignored.
    """
    # Regex for finding a group definition inside a escaped
    # replacement string
    find_group = re.compile("\\\\g<(\\d+|[a-zA-Z_]+)>")

    escaped_replstr = replstr.replace("\\", r"\\")  # escape all backslashes
    group_tolerant_replstr, pos = "", 0
    while 1:
        match = find_group.search(escaped_replstr, pos)
        if not match:
            group_tolerant_replstr += escaped_replstr[pos:]
            break
        start, end = match.span()
        group = escaped_replstr[start + 1 : end]  # unescape group definition
        group_tolerant_replstr += escaped_replstr[pos:start] + group
        pos = end
    return group_tolerant_replstr


def read_text_compat(path):
    """
    Read a text file as utf-8 and fall back to the Windows encoding for files
    written before with the platform default encoding.
    """
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return Path(path).read_text(encoding=WIN_ENCODING)


# ============================================================================#


class Comparable:
    """
    A set of rich comparison operators for implementing in comparable objects.
    To use the mixin above you need to implement a _cmpkey() method that
    returns a key of objects that can be compared, similar to the key().

    See <https://python3porting.com/preparing.htmluse-rich-comparison-operators>
    for original code, license and more details.
    """

    def _compare(self, other, method):
        try:
            return method(self._cmpkey(), other._cmpkey())
        except (AttributeError, TypeError):
            # _cmpkey not implemented, or return different type,
            # so I can't compare with "other".
            return NotImplemented

    def __lt__(self, other):
        return self._compare(other, lambda s, o: s < o)

    def __le__(self, other):
        return self._compare(other, lambda s, o: s <= o)

    def __eq__(self, other):
        return self._compare(other, lambda s, o: s == o)

    def __ge__(self, other):
        return self._compare(other, lambda s, o: s >= o)

    def __gt__(self, other):
        return self._compare(other, lambda s, o: s > o)

    def __ne__(self, other):
        return self._compare(other, lambda s, o: s != o)


class ArgparseHelpFormatter(argparse.RawTextHelpFormatter):
    """Modified help formatter, which outputs section titles in uppercase."""

    _find_line = re.compile(
        r"(?P<title>(\A\w+:|^\w.*?:$))|"
        "((?P<info1>^ *-h, --help *|^ *--version *)(?P<info2>.+$))",
        flags=re.MULTILINE,
    )

    def format_help(self):
        """
        Overwrite the original help formatting and output the section titles in
        uppercase. A title is defined as the first word in the help text with a
        trailing colon or as a word group at the beginning of a line that ended
        with a colon.

        It also replaces the phrase 'optional arguments' with 'options' as it
        is done in python>=3.10.
        """
        helpmsg = super().format_help()

        def optimize_line(matchobj):
            title = matchobj.group("title")
            info = matchobj.group("info1")
            if title:
                if title == "optional arguments:":
                    title = "options:"
                return title.upper()
            elif info:
                msg = matchobj.group("info2").capitalize()
                return matchobj.group("info1") + msg

        return self._find_line.sub(optimize_line, helpmsg)


# ============================================================================#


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
