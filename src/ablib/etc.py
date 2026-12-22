"""A collection of various more or less useful global functions and classes."""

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

CFGFILE_ENCODING = "utf-8"
WIN_ENCODING = "cp1252"

# Path arguments: a string or any path-like object
type StrPath = str | os.PathLike[str]

# ============================================================================ #


def _(s: str) -> str:
    """Translate the string with the gettext service installed at call time.

    It uses an installed translation service even if a module is loaded
    before it. Without an active service the string is returned unchanged.
    """
    return builtins.__dict__.get("_", str)(s)


# ============================================================================ #


def timeit_decorator[**P, R](func: Callable[P, R]) -> Callable[P, R]:
    """Time the calls of the decorated function.

    You can use it like ...::

        @ablib.etc.timeit_decorator
        def test_func():
            [...]
    """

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
    """Return the string combined with an md5 hash of itself or of ``inp``.

    :param s: String.
    :param index: Positive or negative digit, or a character searched from
        right to left.
    :param form: Format definition for the computed hash value.
    :param inp: Input value for the hash; `None` hashes the string itself.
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
    """Return the first span (start, end) inside braces.

    :param s: String.
    :param braces: Start and end brace.
    :param checker: Function called at every brace position with the current
        index; a brace is ignored if it returns `False`. By default it always
        returns `True`.
    """
    start = -1
    depth = 0
    for pos, char in enumerate(s):
        if char == braces[0]:
            if checker(pos):
                if start < 0:
                    start = pos
                depth += 1
        elif char == braces[1] and checker(pos):
            depth -= 1
            if not depth:
                return start + 1, pos
    return 0, 0


def splitcsv(
    s: str, delmiter: str = ";", quotechar: str = '"', fillchars: str = " "
) -> list[str]:
    """Split a line in csv format and return a list of values.

    :param s: Line string.
    :param delmiter: One-character string that separates fields.
    :param quotechar: One-character string that quotes fields containing
        special characters.
    :param fillchars: Leading and trailing characters to remove.
    """
    pattern = f"[{quotechar}][{fillchars}]*[{delmiter}]"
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


def save_eval(expr_str: str, is_raw: bool = False) -> object:
    """Safely evaluate a Python literal or container display string.

    If ``is_raw`` is `False`, the string is cast as a raw string first. It uses
    :func:`ast.literal_eval` internally.
    """
    if not is_raw:
        expr_str = expr_str.encode("unicode-escape").decode()
    return ast.literal_eval(expr_str)


def getweekdays(y: int, w: int) -> list[time.struct_time]:
    """Return a list of time tuples, one for each day of the week.

    :param y: Year.
    :param w: Week.
    """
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

    A number is converted to a Roman numeral string, a string to a number.

    :param number: Roman numeral or decimal number.
    :raises ValueError: If ``number`` can't be converted.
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

    op = not codestr.startswith("-")
    codestr = codestr.lstrip("-" + basetable[0])
    number = 0
    while codestr:
        number += basetable.index(codestr[0]) * (
            len(basetable) ** (len(codestr) - 1)
        )
        codestr = codestr[1:]
    return (op and number) or -number


def escape_replstr(replstr: str) -> str:
    r"""Escape the backslashes in a replacement string, keeping \g groups.

    Group definitions like \g<number> or \g<name> are preserved; others
    like \1 can't be used and are ignored.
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


def read_text_compat(path: StrPath) -> str:
    """Read a text file as utf-8, falling back to the Windows encoding.

    The fallback reads files written before with the platform default
    encoding.
    """
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return Path(path).read_text(encoding=WIN_ENCODING)


# ============================================================================ #


class Comparable:
    """A set of rich comparison operators for comparable objects.

    To use the mixin above you need to implement a _cmpkey() method that
    returns a key of objects that can be compared, similar to the key().

    See <https://python3porting.com/preparing.htmluse-rich-comparison-operators>
    for original code, license and more details.
    """

    # Implemented by the subclass
    _cmpkey: Callable[[], Any]

    def _compare(
        self, other: object, method: Callable[[Any, Any], bool]
    ) -> bool:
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
    """Modified help formatter, which outputs section titles in uppercase."""

    _find_line = re.compile(
        r"(?P<title>(\A\w+:|^\w.*?:$))|"
        "((?P<info1>^ *-h, --help *|^ *--version *)(?P<info2>.+$))",
        flags=re.MULTILINE,
    )

    def format_help(self) -> str:
        """Format the help like the original, but with uppercase section titles.

        A title is defined as the first word in the help text with a
        trailing colon or as a word group at the beginning of a line that ended
        with a colon.

        It also replaces the phrase 'optional arguments' with 'options' as it
        is done in python>=3.10.
        """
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
    """Config file error, e.g. an option value in a wrong format."""

    pass


class Config:
    """Simplified configuration base on :class:`configparser.ConfigParser`.

    It loads the configuration into a pure python dictionary, which can be
    modified with the method :meth:`convert`. This method takes the arguments
    ``section, option, value`` and is expected to return them in the same way,
    but maybe converted.

    Note: Configuration values are interpreted as Python literals for which
    :func:`ast.literal_eval` is used under the hood. Defining values in a
    configuration files makes it necessary to respect these syntax rules for
    Python literals.
    """

    def __init__(self) -> None:
        self.parser: configparser.ConfigParser | None = None
        self.raw: dict[str, dict[str, str]] = {}
        self.modified: dict[str, dict[str, object]] = {}

    def __add(self, section: str, option: str, value: str) -> None:
        self.raw.setdefault(section, {})[option] = value
        evaluated = save_eval(value) if value else ""

        ret = self.convert(section, option, evaluated)
        self.modified.setdefault(ret[0], {})[ret[1]] = ret[2]

    # ========== #

    def convert(
        self, section: str, option: str, value: object
    ) -> tuple[str, str, object]:
        """Return the arguments untouched; override it in a subclass."""
        return section, option, value

    def load(
        self,
        filenames: Iterable[StrPath | None],
        update: bool = False,
        encoding: str | None = CFGFILE_ENCODING,
    ) -> list[Exception]:
        """Load the configuration from a list of ``filenames``.

        If ``encoding`` is `None`, the default platform encoding is used. The
        files are loaded one after the other, e.g. first the default
        configuration, then specific ones with only the divergent options; the
        last value found takes precedence.

        The configuration format must be the same as it is needed for the class
        :class:`configparser.ConfigParser`. Option values are interpreted as
        Python literals. You may use e.g. strings, numbers, tuples, lists,
        dicts. Strings are evaluated as raw strings.

        If ``update`` is `True` the new configurations are loaded additional to
        the maybe already existing ones from a previous loading.

        Return a `list` of errors. If no errors are occurred this list is empty.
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
            except Exception as err:  # noqa: BLE001 - collected
                errors.append(err)

        # Perform value type evaluations and do necessary adaptions
        for section in self.parser.sections():
            for pair in self.parser.items(section):
                option, value = pair
                try:
                    self.__add(section.strip(), option.strip(), value.strip())
                except Exception as err:  # noqa: BLE001 - collected
                    msg = f"Invalid value in option {section}.{option} -> {err}"
                    try:
                        raise ConfigValueError(msg)
                    except ConfigValueError as err:
                        errors.append(err)
        return errors
