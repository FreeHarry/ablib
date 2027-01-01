"""Global helper functions and classes."""

import argparse
import ast
import builtins
import configparser
import datetime
import hashlib
import os
import re
import string
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, cast, overload

#: Default encoding of config files.
CFGFILE_ENCODING = "utf-8"
#: Encoding of files from legacy Windows tools (Western European ANSI).
WIN_ENCODING = "cp1252"

# Path arguments: a string or any path-like object
type StrPath = str | os.PathLike[str]

# ============================================================================ #


def _(s: str) -> str:
    """Return the translation of the string, unchanged without a service.

    The gettext service is looked up at call time, so it may be installed after
    the calling module is loaded.
    """
    return builtins.__dict__.get("_", str)(s)


# ============================================================================ #


def timeit_decorator[**P, R](func: Callable[P, R]) -> Callable[P, R]:
    """Print the runtime of each call of the decorated function in seconds."""

    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        start = time.perf_counter()
        result = func(*args, **kwargs)
        runtime = time.perf_counter() - start
        print(f"{runtime:2.10f}")
        return result

    return wrapper


# ============================================================================ #
# Bind arguments to a function now and call it later, e.g. as wx event handler.
# In functional programming this is partial application (related to currying).
# They differ in the position of the bound arguments and whether the calling
# arguments are passed at all.


def rfunc[R](
    function: Callable[..., R], *args: object, **kwargs: object
) -> Callable[..., R]:
    """Bind ``args`` on the right of the calling arguments.

    The call is ``function(*call_args, *args, **kwargs | call_kwargs)``;
    calling kwargs win. E.g. a wx handler with trailing extras::

        self.Bind(wx.EVT_MENU, rfunc(self.on_open, 3), item)  # on_open(evt, 3)
    """

    def execute(*rest: object, **kwrest: object) -> R:
        combi = dict(kwargs)
        combi.update(kwrest)
        return function(*rest + args, **combi)

    return execute


def lfunc[R](
    function: Callable[..., R], *args: object, **kwargs: object
) -> Callable[..., R]:
    """Bind ``args`` on the left of the calling arguments.

    The call is ``function(*args, *call_args, **kwargs | call_kwargs)``;
    calling kwargs win. E.g. a wx handler with leading extras::

        self.Bind(wx.EVT_MENU, lfunc(self.on_open, 3), item)  # on_open(3, evt)
    """

    def execute(*rest: object, **kwrest: object) -> R:
        combi = dict(kwargs)
        combi.update(kwrest)
        return function(*args + rest, **combi)

    return execute


def ffunc[R](
    function: Callable[..., R], *args: object, **kwargs: object
) -> Callable[..., R]:
    """Freeze the call to ``function(*args, **kwargs)``.

    Calling arguments are ignored. E.g. a wx handler without event::

        self.Bind(wx.EVT_MENU, ffunc(self.on_open, 3), item)  # on_open(3)
    """

    def execute(*rest: object, **kwrest: object) -> R:
        return function(*args, **kwargs)

    return execute


# ============================================================================ #


class ProcessBreakError(Exception):
    """Raise it to break a running process, e.g. on user termination."""


# ============================================================================ #


def insert_hash(
    s: str, index: int | str = "", form: str = "_{h}", inp: str | None = None
) -> str:
    """Return the string with an md5 hash of itself or of ``inp`` inserted.

    :param s: String to extend.
    :param index: Position of the hash, or a character searched from the right;
        without it, the hash is appended.
    :param form: Format string for the hash value :code:`h`.
    :param inp: Input value for the hash; `None` hashes ``s`` itself.
    """
    inpvalue = inp.encode() if inp is not None else s.encode()
    hashvalue = hashlib.md5(inpvalue, usedforsecurity=False).hexdigest()
    if isinstance(index, str):
        index = s.rfind(index)
        if index == -1:
            index = len(s)
    return s[:index] + form.format(h=hashvalue) + s[index:]


def bracespan(
    s: str,
    braces: str = "()",
    checker: Callable[[int], bool] = (lambda pos: True),
) -> tuple[int, int]:
    """Return the span (start, end) inside the first outer pair of braces.

    Without a match, return (0, 0).

    :param s: String to search.
    :param braces: Start and end brace.
    :param checker: Function called with the index of every brace; the brace is
        ignored if it returns `False`.
    """
    start = -1
    depth = 0
    for pos, char in enumerate(s):
        if char == braces[0]:
            if checker(pos):
                if start < 0:
                    start = pos
                depth += 1
        elif char == braces[1] and depth and checker(pos):
            depth -= 1
            if not depth:
                return start + 1, pos
    return 0, 0


def splitcsv(
    s: str, delmiter: str = ";", quotechar: str = '"', fillchars: str = " "
) -> list[str]:
    """Return the list of values of a line in csv format.

    :param s: Line to split.
    :param delmiter: One-character string that separates fields.
    :param quotechar: One-character string that quotes fields containing special
        characters; doubled inside such a field, it stands for itself.
    :param fillchars: Leading and trailing characters to remove.
    """
    fill = f"[{re.escape(fillchars)}]*" if fillchars else ""
    quote = re.escape(quotechar)
    pattern = quote + fill + re.escape(delmiter)
    # Possessive, as a field with many quotes would take exponential time
    field = re.compile(
        f"((?:{quote}{quote}|(?!{pattern}).)*+){pattern}", re.DOTALL
    )
    values = []
    s += delmiter
    while s:
        s = s.lstrip(fillchars)
        if s.startswith(quotechar):
            match = field.match(s, 1)
            if match:
                value, s = match[1], s[match.end() :]
            else:  # a single quote before the closing one
                value, s = re.split(pattern, s[1:], maxsplit=1)
            values.append(value.replace(2 * quotechar, quotechar))
        else:
            value, s = (s).split(delmiter, 1)
            values.append(value.rstrip(fillchars))
    return values


def save_eval(expr_str: str, is_raw: bool = False) -> object:
    """Safely evaluate a Python literal or container display string.

    Backslashes are kept literally, unless ``is_raw`` is `True`.
    """
    if not is_raw:
        expr_str = expr_str.encode("unicode-escape").decode()
    return ast.literal_eval(expr_str)


def getweekdays(y: int, w: int) -> list[time.struct_time]:
    """Return the time tuples of the days of ISO week ``w`` in year ``y``."""
    weekdays = []
    for day in range(-15, 15, 1):
        day = datetime.date(y, 1, 1) + datetime.timedelta(w * 7 + day)
        if day.isocalendar()[1] == w or (weekdays and len(weekdays) < 7):
            weekdays.append(day.timetuple())
            if len(weekdays) == 7:
                break
    return weekdays


@overload
def dec2lat(number: int) -> str: ...
@overload
def dec2lat(number: str) -> int | str: ...
def dec2lat(number: int | str) -> int | str:
    """Convert between Roman numeral strings and decimal numbers.

    A number is converted to a Roman numeral string, a string to a number. Raise
    :exc:`ValueError` if ``number`` can't be converted.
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
        for l_char, d_num in zip(lat, dez, strict=False):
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
        for _i in range(100):
            for l_char, d_num in zip(lat, dez, strict=False):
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
    number: int,
    basetable: str = string.ascii_lowercase,
    length: int | None = None,
    negative_number_sign: str = "-",
) -> str:
    """Encode ``number`` in ``basetable``, padded to ``length``.

    Raise :exc:`ValueError` if ``basetable`` contains the negative sign and
    :exc:`ArithmeticError` if it has less than two characters.
    """
    if negative_number_sign in basetable:
        raise ValueError("negative number sign may not be in basetable")
    elif len(basetable) < 2:
        raise ArithmeticError("basetable must be minimum two chars long")

    op = (number < 0 and negative_number_sign) or ""
    codestr = ""
    while number:
        number, mod = divmod(abs(number), len(basetable))
        codestr = basetable[mod] + codestr
    return op + codestr.rjust(length or 1, basetable[0])


def decode_number(
    codestr: str,
    basetable: str = string.ascii_lowercase,
    negative_number_sign: str = "-",
) -> int:
    """Decode ``codestr`` in ``basetable`` and return its number.

    Raise :exc:`ValueError` if ``basetable`` contains the negative sign and
    :exc:`ArithmeticError` if it has less than two characters.
    """
    if negative_number_sign in basetable:
        raise ValueError("negative number sign may not be in basetable")
    elif len(basetable) < 2:
        raise ArithmeticError("basetable must be minimum two chars long")

    op = not codestr.startswith(negative_number_sign)
    codestr = codestr.removeprefix(negative_number_sign).lstrip(basetable[0])
    number = 0
    while codestr:
        number += basetable.index(codestr[0]) * (
            len(basetable) ** (len(codestr) - 1)
        )
        codestr = codestr[1:]
    return (op and number) or -number


def escape_replstr(replstr: str) -> str:
    r"""Escape the backslashes in a replacement string, keeping \g groups.

    Groups like ``\g<number>`` or ``\g<name>`` still work; others like ``\1``
    become literal text.
    """
    # Regex for finding a group definition inside a escaped
    # replacement string
    find_group = re.compile(r"\\g<(\d+|[^\W\d]\w*)>")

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


def read_text_compat(path: StrPath) -> str:
    """Read a text file as utf-8, falling back to the Windows encoding.

    The fallback is for files written with the platform's default encoding.
    """
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return Path(path).read_text(encoding=WIN_ENCODING)


# ============================================================================ #


class Comparable:
    """Mixin that adds the rich comparison operators.

    Subclasses implement ``_cmpkey()``, which returns the key to compare.

    Original code, licence and details:
    https://python3porting.com/preparing.html#use-rich-comparison-operators
    """

    # Implemented by the subclass
    _cmpkey: Callable[[], Any]

    def _compare(
        self, other: object, method: Callable[[Any, Any], bool]
    ) -> bool:
        """Return the result of ``method`` for the keys of both objects."""
        try:
            # Without _cmpkey on other, the AttributeError below says so
            return method(self._cmpkey(), cast("Comparable", other)._cmpkey())
        except (AttributeError, TypeError):
            # _cmpkey not implemented, or return different type,
            # so I can't compare with "other".
            return NotImplemented

    def __lt__(self, other: object) -> bool:
        return self._compare(other, lambda s, o: s < o)

    def __le__(self, other: object) -> bool:
        return self._compare(other, lambda s, o: s <= o)

    def __eq__(self, other: object) -> bool:
        return self._compare(other, lambda s, o: s == o)

    def __ge__(self, other: object) -> bool:
        return self._compare(other, lambda s, o: s >= o)

    def __gt__(self, other: object) -> bool:
        return self._compare(other, lambda s, o: s > o)

    def __ne__(self, other: object) -> bool:
        return self._compare(other, lambda s, o: s != o)


class ArgparseHelpFormatter(argparse.RawTextHelpFormatter):
    """Help formatter that outputs section titles in uppercase."""

    _find_line = re.compile(
        r"(?P<title>(\A\w+:|^\w.*?:$))|"
        "((?P<info1>^ *-h, --help *|^ *--version *)(?P<info2>.+$))",
        flags=re.MULTILINE,
    )

    def format_help(self) -> str:
        """Return the help with uppercase section titles."""
        helpmsg = super().format_help()

        def optimize_line(matchobj: re.Match[str]) -> str:
            title = matchobj.group("title")
            info = matchobj.group("info1")
            if title:
                if title == "optional arguments:":
                    title = "options:"
                return title.upper()
            elif info:
                msg = matchobj.group("info2").capitalize()
                return matchobj.group("info1") + msg
            # Unreachable: the pattern matches a title or an info line
            return matchobj[0]

        return self._find_line.sub(optimize_line, helpmsg)


# ============================================================================ #


class ConfigValueError(Exception):
    """Raised for a config file error, e.g. a value in a wrong format."""

    pass


class Config:
    """Simplified configuration based on :class:`configparser.ConfigParser`.

    The configuration is loaded into a plain Python dictionary. Override
    :meth:`convert` to modify its values.

    Values in the configuration files are Python literals and must follow their
    syntax, see :func:`ast.literal_eval`.
    """

    def __init__(self) -> None:
        self.parser: configparser.ConfigParser | None = None
        self.raw: dict[str, dict[str, str]] = {}
        self.modified: dict[str, dict[str, object]] = {}

    def __add(self, section: str, option: str, value: str) -> None:
        """Store the raw and the converted value of the option.

        Raise :exc:`ConfigValueError` if the value is invalid.
        """
        self.raw.setdefault(section, {})[option] = value
        try:
            evaluated = save_eval(value) if value else ""
            ret = self.convert(section, option, evaluated)
            self.modified.setdefault(ret[0], {})[ret[1]] = ret[2]
        except Exception as err:
            msg = f"Invalid value in option {section}.{option} -> {err}"
            raise ConfigValueError(msg) from err

    # ========== #

    def convert(
        self, section: str, option: str, value: object
    ) -> tuple[str, str, object]:
        """Return the arguments untouched; override it to convert values."""
        return section, option, value

    def load(
        self,
        filenames: Iterable[StrPath | None],
        update: bool = False,
        encoding: str | None = CFGFILE_ENCODING,
    ) -> list[Exception]:
        """Load the configuration from the files; return a list of errors.

        The files are loaded one after the other, e.g. first the default
        configuration, then specific ones with only the divergent options; the
        last value found takes precedence. With ``update``, they are loaded in
        addition to an existing configuration.

        The files have the format of :class:`configparser.ConfigParser`, with
        Python literals as values (e.g. strings, numbers, tuples, lists, dicts).
        Strings are evaluated as raw strings. If ``encoding`` is `None`, the
        platform's default encoding is used.
        """
        if not update or self.parser is None:
            self.parser = configparser.ConfigParser(interpolation=None)
            self.raw.clear()
            self.modified.clear()

        # Ensure unique files, remove duplicates.
        paths: list[Path] = []
        for name in filenames:
            if name:
                path = Path(name).resolve()
                if path not in paths:
                    paths.append(path)

        # Read the file(s)
        errors: list[Exception] = []
        self.parser.optionxform = lambda optionstr: optionstr
        for fname in paths:
            try:
                self.parser.read(fname, encoding=encoding)
            except (
                configparser.Error,
                OSError,
                ValueError,
                LookupError,
            ) as err:
                errors.append(err)

        # Perform value type evaluations and do necessary adaptions
        for section in self.parser.sections():
            for pair in self.parser.items(section):
                option, value = pair
                try:
                    self.__add(section.strip(), option.strip(), value.strip())
                except ConfigValueError as err:
                    errors.append(err)
        return errors
