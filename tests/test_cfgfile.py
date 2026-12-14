"""Tests for ``ablib.cfgfile``."""

import atexit
import json
import os
from collections import OrderedDict, UserDict
from pathlib import Path

import pytest
import wx
from hypothesis import given
from hypothesis import strategies as st

from ablib import cfgfile


def sample_options():
    """Return options of all supported types."""
    return {
        "01": None,
        "02": True,
        "03": 999,
        "04": -999.999,
        "05": "String with special chars: öäüß^^°$§%$µ",
        "06": (None, False, "'quoted'", '"double"'),
        "07": [(), [[1, 2]], {"Key": 1, (1, 2): "Yes/No"}],
        "08": [wx.Point(12, 13), wx.Size(-1, -1), wx.Rect(1, 2, 3, 4)],
        "09": wx.Colour(10, 20, 30, 40),
        "10": {1, "a"},
        "11": OrderedDict([("öäü", "♥♫☻"), (1, "x")]),
        "12": UserDict({"a": 1}),
        "13": Path("c:/winnt/system32"),
        "14": b"bytes",
        "group_1/01": None,
        "group_1/02": "x",
        "group_2/further/parts": "y",
    }


@pytest.fixture(autouse=True)
def no_exit_save(monkeypatch):
    """Keep test option files from being saved at exit."""
    registered = []
    monkeypatch.setattr(atexit, "register", registered.append)
    return registered


# ============================================================================ #
# Helper functions


def test_getwritabledir(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    assert cfgfile.getwritabledir(str(tmp_path)) == str(tmp_path)
    new = tmp_path / "new"
    assert cfgfile.getwritabledir([str(blocker), str(new)]) == str(new)
    assert new.is_dir()
    assert cfgfile.getwritabledir([str(tmp_path)], "file") == str(tmp_path)
    blocker.chmod(0o444)
    monkeypatch.chdir(new)
    assert cfgfile.getwritabledir([str(tmp_path)], "file") == str(new)
    assert cfgfile.getwritabledir([str(blocker / "x")]) == str(new)


def test_load_legacy(tmp_path):
    path = tmp_path / "legacy_options"
    path.write_text(
        "# app - configuration file\n*---\n\n"
        "'colour' = (255, 0, 0)\n"
        "'list' = ['a',\n"
        "  ~ 'b']\n"
        "'path' = 'c:\\\\temp'\n"
        "'a=b' = 'x = y'\n",
        encoding="utf-8",
    )
    assert cfgfile.load_legacy(path) == {
        "colour": (255, 0, 0),
        "list": ["a", "b"],
        "path": "c:\\temp",
        "a=b": "x = y",
    }


def test_load_legacy_latin1(tmp_path):
    path = tmp_path / "legacy_options"
    path.write_bytes("'größe' : 1\n".encode("latin-1"))
    assert cfgfile.load_legacy(path, sep=":") == {"größe": 1}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("~ 'b']\n'a' = 1\n", "continuation line"),
        ("'a' 1\n", "invalid option line"),
        ("'a = 1\n", "invalid option line"),
    ],
)
def test_load_legacy_invalid(tmp_path, text, message):
    path = tmp_path / "legacy_options"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        cfgfile.load_legacy(path)


# ============================================================================ #
# Transforming


def test_transform_table_registration():
    table = cfgfile.TransformTable()
    assert table.has_type(Path)
    assert table.has_name("wx.Colour")
    assert table.get_values_to_name("set").typ is set
    assert table.get_supertype(type(Path("x"))) is Path
    assert table.get_supertype(int) is None
    with pytest.raises(cfgfile.TransformTableError, match="Type"):
        table.register_transform_type("other", set, list, set)
    with pytest.raises(cfgfile.TransformTableError, match="Name"):
        table.register_transform_type("set", frozenset, list, frozenset)


class Ordered(OrderedDict):
    pass


def test_transformer_round_trip_of_all_types():
    transformer = cfgfile.DataTransformer()
    data = sample_options()
    data["15"] = [Ordered(a=1), Ordered(b=2)]
    assert transformer.to_py(transformer.to_json(data)) == data


json_leaves = (
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats(allow_nan=False)
    | st.text()
)
nested = st.recursive(
    json_leaves,
    lambda children: (
        st.lists(children)
        | st.lists(children).map(tuple)
        | st.dictionaries(st.text() | st.integers(), children)
    ),
    max_leaves=20,
)


@given(nested)
def test_transformer_round_trip(data):
    transformer = cfgfile.DataTransformer()
    assert transformer.to_py(transformer.to_json(data)) == data


def test_transformer_rejects_unknown_types():
    transformer = cfgfile.DataTransformer()
    with pytest.raises(cfgfile.TransformError, match="Forbidden type"):
        transformer.to_json(object())
    with pytest.raises(cfgfile.TransformError, match="Forbidden type"):
        transformer.to_py('{"module": 1}')
    with pytest.raises(cfgfile.TransformError, match="not identifiable"):
        transformer.to_py('{"a": 1, "b": 2}')


def test_wx_colour():
    transformer = cfgfile.DataTransformer()
    colour = wx.Colour(10, 20, 30)
    json_str = transformer.to_json({"colour": colour})
    assert transformer.to_py(json_str)["colour"] == colour


# ============================================================================ #
# Option files


def test_save_and_load_options(tmp_path, no_exit_save):
    path = tmp_path / "sub" / "options.cfg"
    opt1 = cfgfile.CfgFile(str(path), title="Fictional App")
    assert no_exit_save == [opt1.save]
    opt1.update(sample_options())
    assert opt1.save() is None
    text = path.read_text(encoding="utf-8")
    assert text.startswith("#====")
    assert "# Configuration file of Fictional App" in text
    assert "\n[group_1]\n01=null\n" in text
    opt2 = cfgfile.CfgFile(str(path), save_at_system_exit=False)
    assert opt2.load() is None
    assert opt2 == opt1


def test_save_without_grouping(tmp_path):
    path = tmp_path / "options.cfg"
    opt = cfgfile.CfgFile(str(path), save_at_system_exit=False, grouping=False)
    opt["a/b"] = 1
    opt.save()
    assert "a/b=1" in path.read_text(encoding="utf-8")
    opt.load()
    assert opt == {"a/b": 1}


def test_save_replaces_existing_file(tmp_path):
    path = tmp_path / "options.cfg"
    path.write_text("old=1\n", encoding="utf-8")
    opt = cfgfile.CfgFile(str(path), save_at_system_exit=False)
    opt["new"] = 2
    opt.save()
    assert "old" not in path.read_text(encoding="utf-8")
    assert sorted(os.listdir(tmp_path)) == ["options.cfg"]


def test_file_without_extension_is_renamed(tmp_path):
    old = tmp_path / "options"
    old.write_text("a=1\n", encoding="utf-8")
    path = tmp_path / "options.cfg"
    opt = cfgfile.CfgFile(str(path), save_at_system_exit=False)
    assert not old.exists()
    opt.load()
    assert opt == {"a": 1}


def test_load_ignores_invalid_lines(tmp_path, capsys):
    path = tmp_path / "options.cfg"
    path.write_text(
        "# comment\nno separator\n/x=1\n[a=b]\n=1\n[g]\nopt=2\nbad=[\n",
        encoding="utf-8",
    )
    opt = cfgfile.CfgFile(str(path), save_at_system_exit=False)
    error = opt.load()
    assert isinstance(error, json.JSONDecodeError)
    assert opt == {"g/opt": 2}
    assert "Problem in line 7 at option 'g/bad'" in capsys.readouterr().err


def test_load_unreadable_file(tmp_path, capsys):
    opt = cfgfile.CfgFile(str(tmp_path), save_at_system_exit=False)
    assert isinstance(opt.load(), IsADirectoryError)
    assert (
        "Warning in module ablib.cfgfile at loading" in capsys.readouterr().err
    )


def test_load_with_default_tidy_and_sort(tmp_path):
    path = tmp_path / "options.cfg"
    path.write_text("b=2\nold=0\na=1\n", encoding="utf-8")
    opt = cfgfile.CfgFile(str(path), save_at_system_exit=False)
    default = {"a": 0, "b": 0, "c": 3}
    opt.load(default, tidy=True, sort=True)
    assert list(opt.items()) == [("a", 1), ("b", 2), ("c", 3)]
    assert opt.discarded == {"old": 0}
    opt.load(default, sort=True)
    assert list(opt) == ["a", "b", "c", "old"]
    opt.load(default)
    assert list(opt) == ["b", "old", "a", "c"]


def test_rename_and_reset(tmp_path):
    opt = cfgfile.CfgFile(str(tmp_path / "o.cfg"), save_at_system_exit=False)
    opt.rename({"a": "b"})
    opt.update(a=1, c=2)
    opt.rename({"a": "b", "c": "c", "x": "y"})
    assert opt == {"b": 1, "c": 2}
    opt.reset({"b": 0, "c": 0}, "c")
    assert opt == {"b": 1, "c": 0}
    opt.reset({"b": 0, "c": 5})
    assert opt == {"b": 0, "c": 5}


def test_save_rejects_non_string_options(tmp_path):
    path = tmp_path / "options.cfg"
    opt = cfgfile.CfgFile(str(path), save_at_system_exit=False, grouping=False)
    opt[1] = 1
    assert isinstance(opt.save(), cfgfile.OptionError)
    opt.grouping = True
    assert isinstance(opt.save(), TypeError)


@pytest.mark.parametrize("option", [" a", "a=b", "#a", "/a", "[a", "g/[a"])
def test_save_rejects_invalid_options(tmp_path, option, capsys):
    path = tmp_path / "options.cfg"
    opt = cfgfile.CfgFile(str(path), save_at_system_exit=False)
    opt[option] = 1
    assert isinstance(opt.save(), cfgfile.OptionError)
    assert "at saving" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []
