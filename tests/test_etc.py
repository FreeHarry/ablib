"""Tests for :mod:`ablib.etc`."""

import argparse
import builtins
import configparser
import re
import string
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ablib import etc

# ============================================================================ #
# Translation and decorators


def test_translate_without_service_returns_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delattr(builtins, "_", raising=False)
    assert etc._("Hello") == "Hello"


def test_translate_uses_installed_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(builtins, "_", str.upper, raising=False)
    assert etc._("Hello") == "HELLO"


def test_timeit_decorator_prints_runtime(
    capsys: pytest.CaptureFixture[str],
) -> None:
    decorated = etc.timeit_decorator(lambda a, b=0: a + b)
    assert decorated(1, b=2) == 3
    assert re.fullmatch(r"\d+\.\d{10}\n", capsys.readouterr().out)


# ============================================================================ #
# Partial application


def collect(
    *args: object, **kwargs: object
) -> tuple[tuple[object, ...], dict[str, object]]:
    return args, kwargs


def test_rfunc_binds_args_right_and_call_kwargs_win() -> None:
    func = etc.rfunc(collect, 1, x=1)
    assert func("evt") == (("evt", 1), {"x": 1})
    assert func("evt", x=2) == (("evt", 1), {"x": 2})


def test_lfunc_binds_args_left_and_call_kwargs_win() -> None:
    func = etc.lfunc(collect, 1, x=1)
    assert func("evt") == ((1, "evt"), {"x": 1})
    assert func("evt", x=2) == ((1, "evt"), {"x": 2})


def test_ffunc_ignores_call_arguments() -> None:
    func = etc.ffunc(collect, 1, x=1)
    assert func("evt", x=2) == ((1,), {"x": 1})


# ============================================================================ #
# String helpers


def test_insert_hash_before_last_index_char() -> None:
    result = etc.insert_hash("file.txt", ".")
    assert re.fullmatch(r"file_[0-9a-f]{32}\.txt", result)


def test_insert_hash_appends_without_index_char() -> None:
    assert re.fullmatch(r"name_[0-9a-f]{32}", etc.insert_hash("name", "#"))


def test_insert_hash_at_position_with_format_and_input() -> None:
    same = etc.insert_hash("ab", 1, "[{h}]", inp="x")
    assert same == etc.insert_hash("ab", 1, "[{h}]", inp="x")
    assert same != etc.insert_hash("ab", 1, "[{h}]")
    assert re.fullmatch(r"a\[[0-9a-f]{32}\]b", same)


def test_bracespan_returns_outer_span() -> None:
    assert etc.bracespan("a(b(c)d)e") == (2, 7)


def test_bracespan_without_braces() -> None:
    assert etc.bracespan("abc") == (0, 0)


def test_bracespan_ignores_leading_end_brace() -> None:
    assert etc.bracespan(")(a)") == (2, 3)


def test_bracespan_checker_and_own_braces() -> None:
    assert etc.bracespan("(a)(b)", checker=lambda pos: pos > 2) == (4, 5)
    assert etc.bracespan("[x]", braces="[]") == (1, 2)


def test_splitcsv_with_quotes_and_fill_chars() -> None:
    assert etc.splitcsv('a; "b;c" ; d') == ["a", "b;c", "d"]
    assert etc.splitcsv("1,2", delmiter=",") == ["1", "2"]


def test_splitcsv_takes_special_characters_literally() -> None:
    assert etc.splitcsv('"a"*b";c', fillchars="") == ['a"*b', "c"]
    assert etc.splitcsv('"a^b"^c', delmiter="^") == ["a^b", "c"]


@pytest.mark.parametrize(
    ("line", "values"),
    [
        ('"a""b";c', ['a"b', "c"]),
        ('"a"";b" ; c', ['a";b', "c"]),
        ('"""a""";""', ['"a"', ""]),
        ('"a"";b', ['a"', "b"]),  # not doubled correctly
    ],
)
def test_splitcsv_with_doubled_quotes(line: str, values: list[str]) -> None:
    assert etc.splitcsv(line) == values


@given(st.lists(st.text(alphabet='ab"; '), min_size=1))
def test_splitcsv_reads_quoted_fields(values: list[str]) -> None:
    line = ";".join('"{}"'.format(v.replace('"', '""')) for v in values)
    assert etc.splitcsv(line) == values


def test_save_eval_keeps_backslashes() -> None:
    assert etc.save_eval(r"'C:\temp'") == "C:\\temp"
    assert etc.save_eval("[1, 'ä']") == [1, "ä"]


def test_save_eval_raw_interprets_escapes() -> None:
    assert etc.save_eval(r"'C:\temp'", is_raw=True) == "C:\temp"


def test_save_eval_rejects_code() -> None:
    with pytest.raises(ValueError, match="malformed"):
        etc.save_eval("print(1)")


def test_getweekdays_returns_iso_week() -> None:
    days = etc.getweekdays(2024, 1)
    assert [(d.tm_mon, d.tm_mday) for d in days] == [
        (1, n) for n in range(1, 8)
    ]
    assert [d.tm_wday for d in days] == list(range(7))


@given(st.integers(min_value=1, max_value=4999))
def test_dec2lat_round_trip(number: int) -> None:
    latin = etc.dec2lat(number)
    assert latin.isalpha()
    assert etc.dec2lat(latin) == number
    assert etc.dec2lat(latin.lower()) == number


def test_dec2lat_known_values() -> None:
    assert etc.dec2lat(1994) == "MCMXCIV"
    assert etc.dec2lat("XIV") == 14


@pytest.mark.parametrize("value", ["", 0, 5000, "ABC", "MMMMM", "1.5"])
def test_dec2lat_invalid(value: str | int) -> None:
    with pytest.raises(ValueError, match="not possible"):
        etc.dec2lat(value)


@given(st.integers(), st.integers(min_value=0, max_value=8))
def test_encode_decode_number_round_trip(number: int, length: int) -> None:
    code = etc.encode_number(number, length=length)
    assert len(code.lstrip("-")) >= max(length, 1)
    assert etc.decode_number(code) == number


def test_encode_number_with_own_table() -> None:
    assert etc.encode_number(5, "01") == "101"
    assert etc.encode_number(0) == "a"
    assert etc.decode_number("101", "01") == 5


def test_number_with_own_negative_sign() -> None:
    code = etc.encode_number(-5, "01", length=6, negative_number_sign="~")
    assert code == "~000101"
    assert etc.decode_number(code, "01", negative_number_sign="~") == -5
    # The minus sign may be part of the table then
    code = etc.encode_number(-5, "0-", negative_number_sign="~")
    assert code == "~-0-"
    assert etc.decode_number(code, "0-", negative_number_sign="~") == -5


def test_encode_number_rejects_invalid_tables() -> None:
    with pytest.raises(ValueError, match="sign"):
        etc.encode_number(1, "a-b")
    with pytest.raises(ArithmeticError):
        etc.encode_number(1, "a")


def test_decode_number_rejects_invalid_tables() -> None:
    with pytest.raises(ValueError, match="sign"):
        etc.decode_number("b", "a-b")
    with pytest.raises(ArithmeticError):
        etc.decode_number("a", "a")


def test_escape_replstr_keeps_named_and_numbered_groups() -> None:
    repl = etc.escape_replstr(r"a\b\g<1>\g<name2>\1")
    assert re.sub(r"(?P<name2>x)", repl, "x") == r"a\bxx\1"


# Without the "g" of a group
@given(st.text(alphabet=string.ascii_letters.replace("g", "") + "\\<>"))
def test_escape_replstr_is_literal_without_groups(text: str) -> None:
    assert re.sub("x", etc.escape_replstr(text), "x") == text


def test_read_text_compat_reads_both_encodings(tmp_path: Path) -> None:
    path = tmp_path / "compat.txt"
    path.write_text("Größe", encoding="utf-8")
    assert etc.read_text_compat(path) == "Größe"
    path.write_text("Größe", encoding=etc.WIN_ENCODING)
    assert etc.read_text_compat(path) == "Größe"


# ============================================================================ #
# Classes


class Version(etc.Comparable):
    def __init__(self, *parts: int) -> None:
        self.parts = parts

    def _cmpkey(self) -> tuple[int, ...]:
        return self.parts


def test_comparable_operators() -> None:
    low, high = Version(1, 2), Version(1, 10)
    assert low < high
    assert low <= high
    assert high > low
    assert high >= low
    assert low != high
    assert low == Version(1, 2)


def test_comparable_with_foreign_object() -> None:
    assert Version(1) != object()
    with pytest.raises(TypeError):
        assert Version(1) < object()


def test_argparse_help_formatter_uppercases_titles() -> None:
    parser = argparse.ArgumentParser(
        prog="demo", formatter_class=etc.ArgparseHelpFormatter
    )
    parser.add_argument("--version", action="version", version="1")
    text = parser.format_help()
    assert text.startswith("USAGE:")
    assert "OPTIONS:" in text
    assert "Show this help message and exit" in text
    assert "Show program's version number and exit" in text


def test_argparse_help_formatter_renames_optional_arguments() -> None:
    formatter = etc.ArgparseHelpFormatter("demo")
    formatter.add_text("optional arguments:\nkeep")
    assert formatter.format_help().strip() == "OPTIONS:\nkeep"


class UpperConfig(etc.Config):
    def convert(
        self, section: str, option: str, value: object
    ) -> tuple[str, str, object]:
        return section.upper(), option, value


def write_ini(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_config_loads_literals_and_later_files_win(tmp_path: Path) -> None:
    base = write_ini(
        tmp_path / "base.ini",
        "[main]\nnumber = 1\npath = 'C:\\temp'\nempty =\nItems = [1, 2]\n",
    )
    user = write_ini(tmp_path / "user.ini", "[main]\nnumber = 2\n")
    cfg = etc.Config()
    assert cfg.load([base, user, user, ""]) == []
    assert cfg.modified == {
        "main": {"number": 2, "path": "C:\\temp", "empty": "", "Items": [1, 2]}
    }
    assert cfg.raw["main"]["number"] == "2"


def test_config_convert_and_update(tmp_path: Path) -> None:
    first = write_ini(tmp_path / "a.ini", "[a]\nx = 1\n")
    second = write_ini(tmp_path / "b.ini", "[b]\ny = 2\n")
    cfg = UpperConfig()
    cfg.load([first])
    cfg.load([second], update=True)
    assert cfg.modified == {"A": {"x": 1}, "B": {"y": 2}}
    cfg.load([second])
    assert cfg.modified == {"B": {"y": 2}}


def test_config_collects_errors(tmp_path: Path) -> None:
    invalid = write_ini(tmp_path / "invalid.ini", "[a]\nx = not literal\n")
    broken = write_ini(tmp_path / "broken.ini", "no section\n")
    errors = etc.Config().load([invalid, broken])
    assert isinstance(errors[0], configparser.Error)
    assert isinstance(errors[1], etc.ConfigValueError)
    assert "a.x" in str(errors[1])
