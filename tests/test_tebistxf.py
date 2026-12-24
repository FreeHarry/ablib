"""Tests for :mod:`ablib.tebistxf`."""

import configparser
import io
import re
from pathlib import Path

import pytest

from ablib import tebistxf

HEADER = """\
********************************************************************************
* Tebis Tool Exchange Format
Version              : 2.3
Date                 : 01.01.2020
Time                 : 12:00
*-------------------------------------------------------------------------------
"""

BODY_T3_5 = """\
Folder               : 'Mills'
 Comment             : 'Folder note'
 Comment             : no quotes
 Comment             :bare
 Color               : 1
Tool                 : 'T1', 'End mill'
 Diameter            : 10.50
 Comment             : 'Second line'
Shaft                : 'S1', 'Shaft part'
 Length              : 50
 Comment             : 'Shaft note'
End                  : 'S1'
End                  : 'T1'
End                  : 'Mills'
ToolSet              : 'Set1', 'A set'
 Tool                : 'T2', 'x'
 End                 : 'T2'
End                  : 'Set1'
ToolSet              : 'ToolSet-Manager'
End                  : 'ToolSet'
Holder               : 'N1', 'x', 'desc'
 Layer               : 'L1', 'not a part'
End                  : 'N1', 'x'
"""

BODY_T3_4 = """\
Tool                 : 'T1', 'End mill'
 Diameter            : 10
End 'T1'
"""


def read_txf(text: str, name: str = "sample.txf") -> tebistxf.TxfFile:
    fobj = io.StringIO(text)
    fobj.name = name
    txf = tebistxf.TxfFile(name)
    txf.readfobj(fobj)
    return txf


def write_txf(txf: tebistxf.TxfFile) -> str:
    out = io.StringIO()
    txf.writefobj(out)
    return out.getvalue()


# ============================================================================ #
# Helper functions


def test_get_line_format_pads_key() -> None:
    assert tebistxf.get_line_format(4).format("ab", "1") == "ab  : 1\n"
    assert tebistxf.get_line_format(None) == tebistxf.get_line_format()


def test_update_header_sets_date_and_time_and_removes_db_info() -> None:
    lines = [
        "Date : old",
        "Time : old",
        "ExportFileName : 'x'",
        "ExportFileUUID : 'y'",
        "no separator",
    ]
    updated = tebistxf.update_header(lines, remove_tool_db_info=True)
    assert len(updated) == 3
    assert re.fullmatch(r"Date : \d\d\.\d\d\.\d{4}", updated[0])
    assert re.fullmatch(r"Time : \d\d:\d\d", updated[1])
    assert updated[2] == "no separator"
    assert len(tebistxf.update_header(lines)) == 5


def test_get_part_start_of_folder_with_comments() -> None:
    folder = tebistxf.Folder(name="F")
    folder.appendcomment("a")
    folder.appendcomment("b")
    lform = tebistxf.get_line_format(8)
    assert tebistxf.get_part_start(folder, lform) == (
        "Folder  : 'F'\n Comment: 'a'\n Comment: 'b'\n"
    )


def test_get_part_start_of_part_single_and_multi_comment() -> None:
    part = tebistxf.Part("Tool", "T", "a\nb")
    part.setlineformat(5)
    assert tebistxf.get_part_start(part) == "Tool : 'T', 'a|b'\n"
    assert tebistxf.get_part_start(part, multi_comment=True) == (
        "Tool : 'T', 'a'\n Comment: 'b'\n"
    )


def test_get_part_end_both_types() -> None:
    part = tebistxf.Part("Tool", "T")
    part.setlineformat(4)
    assert (
        tebistxf.get_part_end(part, tebistxf.CLOSE_PART_TYP_T3_4) == "End 'T'\n"
    )
    assert tebistxf.get_part_end(part, tebistxf.CLOSE_PART_TYP_T3_5) == (
        "End : 'T'\n"
    )
    assert tebistxf.get_part_end("N", tebistxf.CLOSE_PART_TYP_T3_5).startswith(
        "End" + " " * (tebistxf.KEY_LENGTH - 3) + ": 'N'"
    )


def test_quote_url_id_round_trip() -> None:
    assert tebistxf.quote_url_id("ä b") == "%E4%20b"
    assert tebistxf.unquote_url_id("%E4%20b") == "ä b"


@pytest.mark.parametrize(
    ("error", "args"),
    [
        (tebistxf.TxfSectionError, ("k", 1, "a", "b")),
        (tebistxf.TxfLineFormatError, (1, "line")),
        (tebistxf.ReplaceDataError, (1, "line")),
        (tebistxf.MissingVersionError, ()),
        (tebistxf.DifferentClosePartTypesError, (1, "line")),
        (tebistxf.UpdateChildError, ("k", int, str)),
        (tebistxf.RenameChildError, ("typ", "name")),
    ],
)
def test_errors_have_messages(
    error: type[Exception], args: tuple[object, ...]
) -> None:
    assert str(error(*args))


# ============================================================================ #
# Data objects


def test_base_data_holds_data_lines() -> None:
    part = tebistxf.Part("Tool", "T")
    part.setlineformat(3)
    part.appenddata(("A", "1"))
    part.appenddata(("A", "2"))
    part.appenddata(("b", "3"))
    assert part.getdatastr() == "A  : 1\nA  : 2\nb  : 3\n"
    assert part.getwritedatastr() == " A : 1\n A : 2\n b : 3\n"
    assert part.getdatadict() == {"A": "1", "A-1": "2", "b": "3"}
    assert part.getdatadict(lowercase_keys=True) == {
        "a": "1",
        "a-1": "2",
        "b": "3",
    }
    assert part.getdict()["name"] == "T"
    part.setdata([])
    assert part.getdata() == []


def test_base_data_children() -> None:
    tree = tebistxf.Tree()
    assert bool(tree)
    assert not tree.haschildren()
    second = tree.setchild("B", tebistxf.Folder())
    first = tebistxf.Folder()
    first.setsortid(0)
    second.setsortid(1)
    tree.setchild("A", first)
    assert tree.haschildren()
    assert tree.existchild("a")
    assert tree.getchild("missing", 1) == 1
    assert [c.name for c in tree.getchildren()] == ["A", "B"]
    assert len(tree) == 2
    assert [path for path, _child in tree] == [("A",), ("B",)]
    assert tree.deletechild("A") is first


def test_base_data_alpha_sort(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tebistxf, "SORT_ALPHA", True)
    tree = tebistxf.Tree()
    tree.setchild("b", tebistxf.Folder())
    tree.setchild("a", tebistxf.Folder())
    assert [c.name for c in tree.getchildren()] == ["a", "b"]
    assert [name for name, _c in tree.getchilditems()] == ["a", "b"]


def test_setchild_update_keeps_children_of_folders() -> None:
    tree = tebistxf.Tree()
    old = tree.setchild("F", tebistxf.Folder())
    old.setchild("child", tebistxf.Part())
    new = tree.setchild("f", tebistxf.Folder())
    assert new.name == "f"
    assert new.existchild("child")
    assert tree.setchild("F", tebistxf.Folder(), update=False) is new


def test_setchild_update_keeps_the_place() -> None:
    tree = tebistxf.Tree()
    for name in ("B", "A", "B"):
        tree.setchild(name, tebistxf.Folder())
    assert [c.name for c in tree.getchildren()] == ["B", "A"]


def test_setchild_update_with_other_class_fails() -> None:
    tree = tebistxf.Tree()
    tree.setchild("x", tebistxf.Folder())
    message = "key 'x'. Object type 'Part' unequal 'Folder'"
    with pytest.raises(tebistxf.UpdateChildError, match=message):
        tree.setchild("x", tebistxf.Part())


def test_part_subparts_and_comments() -> None:
    part = tebistxf.Part("Tool", "T")
    assert not part.hassubparts()
    part.appendcomment("note", subpart=0)
    sub = tebistxf.SubPart("Shaft", "S")
    part.addsubpart(sub)
    part.appenddata(("L", "1"), subpart=0)
    part.appendcomment("a", subpart=0)
    part.appendcomment("b", subpart=0)
    assert part.hassubparts()
    assert part.getsubparts() == [sub]
    assert sub.getsubparts() == []
    assert sub.data == [("L", "1")]
    assert sub.desc == "a\nb"
    assert part.desc == "note"
    copied = tebistxf.Part()
    copied.update(part)
    assert copied.name == "T"


def test_tree_paths() -> None:
    tree = tebistxf.Tree()
    tree.set(("A", "B", "part"), tebistxf.Part("Tool"))
    tree.set((), tebistxf.Part())
    assert isinstance(tree.get(("A", "B")), tebistxf.Folder)
    assert tree.exist(("a", "b", "PART"))
    assert not tree.exist(("A", "missing", "x"))
    copied = tree.getcopy(("A",))
    assert copied is not None
    assert copied is not tree.get(("A",))
    copy2 = tree.getcopy(copied)
    assert copy2 is not None
    assert copy2.name == "A"
    popped = tree.pop(("A", "B", "part"))
    assert popped is not None
    assert popped.typ == "Tool"
    assert tree.pop(()) is None
    tree.set(("A", "C"), tebistxf.Folder())
    folder = tree.get(("A",))
    assert folder is not None
    child = folder.getchild("C")
    assert child is not None
    child.setsortid(5)
    tree.setnewsortid(("A",))
    assert [c.getsortid() for c in folder.getchildren()] == [0, 1]


RENAME_PATTERN = " ".join(
    [
        "D$(Diameter,{:.3f}<0)",
        "$(name,,digits)",
        "$(name,,named)",
        "$(com,{:>5})",
        "$(Missing)",
        "$(Diameter,{:d})",
        "$(Diameter,{:x}<0)",
        "$$(typ)",
    ]
)
RENAME_CFG = rf"""
[Searcher]
digits = '\\d+'
named = '(?P<target>[A-Z])\\d'

[Tool]
pattern = {RENAME_PATTERN}
"""


def test_tree_rename_parts(capsys: pytest.CaptureFixture[str]) -> None:
    configp = configparser.ConfigParser(interpolation=None)
    configp.read_string(RENAME_CFG)
    tree = tebistxf.Tree()
    for name in ("T1", "X1"):
        part = tebistxf.Part("Tool", name, "abc")
        part.appenddata(("Diameter", "10.50"))
        tree.set(("F", name), part)
    tree.set(("F", "H"), tebistxf.Part("Holder", "H"))
    folder = tree.get(("F",))
    assert folder is not None
    child = folder.getchild("x1")
    assert child is not None
    child.setsortid(9)
    tree.rename_parts(configp, log=True)
    names = sorted(c.name for c in folder.getchildren())
    assert names == [
        "D10.5 1 T   abc ~ 10.50 10.5 $$(typ)",
        "D10.5 1 X   abc ~ 10.50 10.5 $$(typ)",
        "H",
    ]
    assert "Tool: 'T1' => 'D10.5 1 T" in capsys.readouterr().out


def test_tree_rename_parts_below_path() -> None:
    configp = configparser.ConfigParser(interpolation=None)
    configp.read_string("[Searcher]\n[Tool]\npattern = new\n")
    tree = tebistxf.Tree()
    for path in (("F", "a"), ("F", "Sub", "b"), ("G", "c")):
        tree.set(path, tebistxf.Part("Tool", path[-1]))
    tree.rename_parts(configp, ("F",))
    assert tree.exist(("F", "new"))
    assert tree.exist(("F", "Sub", "new"))
    assert not tree.exist(("F", "a"))
    assert tree.exist(("G", "c"))
    with pytest.raises(KeyError):
        tree.rename_parts(configp, ("missing",))


def test_tree_rename_parts_adds_index_to_doubled_names() -> None:
    configp = configparser.ConfigParser(interpolation=None)
    configp.read_string("[Searcher]\n[Tool]\npattern = same\n")
    tree = tebistxf.Tree()
    for name in ("a", "b", "c"):
        tree.set((name,), tebistxf.Part("Tool", name))
    tree.rename_parts(configp)
    assert sorted(c.name for c in tree.getchildren()) == [
        "same",
        "same (1)",
        "same (2)",
    ]


def test_tree_rename_parts_changes_the_case() -> None:
    configp = configparser.ConfigParser(interpolation=None)
    configp.read_string("[Searcher]\n[Tool]\npattern = NAME\n")
    tree = tebistxf.Tree()
    tree.set(("name",), tebistxf.Part("Tool", "name"))
    tree.rename_parts(configp)
    assert [c.name for c in tree.getchildren()] == ["NAME"]


# ============================================================================ #
# Reading and writing


def test_read_header_type_and_version() -> None:
    txf = read_txf(HEADER + BODY_T3_5)
    assert txf.typ == "Tool"
    assert txf.version == "2.3"
    assert txf.header[-1].startswith("Time")
    assert txf.sepindent == tebistxf.KEY_LENGTH
    assert txf.close_part_type == tebistxf.CLOSE_PART_TYP_T3_5


def test_read_folder_parts_and_subparts() -> None:
    txf = read_txf(HEADER + BODY_T3_5)
    folder = txf.lib.get(("Mills",))
    assert isinstance(folder, tebistxf.Folder)
    assert folder.desc == "Folder note\nno quotes\nbare"
    assert folder.data == [("Color", "1")]
    tool = txf.lib.get(("Mills", "T1"))
    assert (tool.typ, tool.desc) == ("Tool", "End mill\nSecond line")
    assert tool.data == [("Diameter", "10.50")]
    (shaft,) = tool.getsubparts()
    assert (shaft.name, shaft.desc, shaft.data) == (
        "S1",
        "Shaft part\nShaft note",
        [("Length", "50")],
    )


def test_read_bundles_and_corrected_names() -> None:
    txf = read_txf(HEADER + BODY_T3_5)
    bundle = txf.lib.get(("Set1",))
    assert bundle.typ == "ToolSet"
    assert bundle.data == [("Tool", "'T2', 'x'"), ("End", "'T2'")]
    assert txf.lib.get(("ToolSet",)).typ == "ToolSet"
    holder = txf.lib.get(("N1', 'x",))
    assert holder.desc == "desc"
    assert holder.data == [("Layer", "'L1', 'not a part'")]
    paths = [path for path, _obj in txf.iterate()]
    assert paths == [("Mills",), ("Set1",), ("ToolSet",), ("N1', 'x",)]
    assert len(list(txf.iterate(True))) == 5


def test_read_reports_progress() -> None:
    sizes = []
    fobj = io.StringIO(HEADER + BODY_T3_4)
    fobj.name = "x.txf"
    tebistxf.TxfFile("x.txf").readfobj(fobj, sizes.append)
    assert sum(sizes) == len(HEADER + BODY_T3_4)


def test_write_round_trip_t3_5() -> None:
    txf = read_txf(HEADER + BODY_T3_5)
    text = write_txf(txf)
    assert "Shaft                : 'S1', 'Shaft part'\n" in text
    assert " Comment             : 'Shaft note'\n" in text
    assert "End                  : 'Mills'\n" in text
    again = read_txf(text)
    assert [p for p, _o in again.iterate(True)] == [
        p for p, _o in txf.iterate(True)
    ]


def test_write_round_trip_t3_4_and_nested_folders() -> None:
    body = (
        "Folder : 'A'\nFolder : 'B'\n" + BODY_T3_4 + "End 'B'\nEnd 'A'\n"
        "Folder : 'C'\nEnd 'C'\n"
    )
    txf = read_txf(HEADER + body)
    assert txf.close_part_type == tebistxf.CLOSE_PART_TYP_T3_4
    text = write_txf(txf)
    assert "End 'T1'\nEnd 'B'\nEnd 'A'\n" in text
    assert text.endswith("End 'C'\n")
    assert read_txf(text).lib.exist(("A", "B", "T1"))


@pytest.mark.parametrize(
    "body",
    [
        "Tool : 'T1', 'x'\nEnd : 'T2'\n",
        "Tool : 'T1', 'x'\nEnd 'T1'\nTool : 'T2', 'x'\nEnd : 'T2'\n",
        "Tool : 'T1', 'x'\nEnd : 'T1'\nTool : 'T2', 'x'\nEnd 'T2'\n",
        "Folder : 'F'\nEnd 'F\n",
    ],
)
def test_read_invalid_endings(body: str) -> None:
    with pytest.raises(
        (
            tebistxf.TxfSectionError,
            tebistxf.DifferentClosePartTypesError,
            tebistxf.TxfLineFormatError,
        )
    ):
        read_txf(HEADER + body)


def test_read_without_version_fails() -> None:
    with pytest.raises(tebistxf.MissingVersionError):
        read_txf("* Tebis Tool Exchange Format\n")


def test_setheader_accepts_string_and_header_helpers() -> None:
    txf = tebistxf.TxfFile("x.txf")
    txf.setheader("* Tebis Job Exchange Format\n\nVersion : 1\nExtra : x")
    assert (txf.typ, txf.version) == ("Job", "1")
    assert txf.getheaderstr().endswith("Extra : x\n")
    assert txf.get_db_path() is None
    txf.update_db_path("new.tool")
    txf.header.append(" ExportFileName : 'old.tool'")
    txf.update_db_path("new.tool")
    assert txf.get_db_path() == Path("new.tool")
    txf.header.append("")
    assert txf.getheaderstr().endswith("'new.tool'\n")


def test_update_takes_other_file_but_keeps_name() -> None:
    txf = tebistxf.TxfFile("a.txf")
    other = read_txf(HEADER + BODY_T3_4, "b.txf")
    txf.update(other)
    txf.update("not a txf file")
    assert txf.fname == Path("a.txf")
    assert txf.version == "2.3"


def test_write_without_reading_does_nothing(tmp_path: Path) -> None:
    assert tebistxf.TxfFile(str(tmp_path / "x.txf")).write() is None
    assert not (tmp_path / "x.txf").exists()


def test_read_and_write_file(tmp_path: Path) -> None:
    path = tmp_path / "job.txf"
    path.write_text(
        HEADER.replace("Tool", "Job") + BODY_T3_4, encoding=tebistxf.ENCODING
    )
    txf = tebistxf.TxfFile(str(path))
    txf.read()
    steps = []
    assert txf.write(progressfunc=steps.append) is None
    assert steps == [1]
    assert "End 'T1'" in path.read_text(encoding=tebistxf.ENCODING)
    assert [p.name for p in tmp_path.iterdir()] == ["job.txf"]


# ============================================================================ #
# Tool db


@pytest.fixture
def tooldir(tmp_path: Path) -> Path:
    (tmp_path / "template.cnf").write_bytes(b"TEMPLATE")
    (tmp_path / "src.tool").write_bytes(b"SOURCE")
    return tmp_path


@pytest.fixture
def no_tebis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tebistxf, "find_tool_db_template", lambda: None)


def make_txf(
    path: Path, db_name: Path | None = None, typ: str = "Tool"
) -> tebistxf.TxfFile:
    lines = [f"* Tebis {typ} Exchange Format", "Version              : 2.3"]
    if db_name:
        lines.append(f"ExportFileName       : '{db_name}'")
        lines.append("ExportFileUUID       : '1234'")
    path.write_text("\n".join(lines) + "\n", encoding=tebistxf.ENCODING)
    txf = tebistxf.TxfFile(str(path))
    txf.read()
    return txf


def read_text(path: Path) -> str:
    return path.read_text(encoding=tebistxf.ENCODING)


def test_source_db_is_copied(tooldir: Path) -> None:
    txf = make_txf(tooldir / "src.txf", tooldir / "src.tool")
    template = str(tooldir / "template.cnf")
    assert txf.write(str(tooldir / "a.txf"), tool_db=template) is None
    assert (tooldir / "a.tool").read_bytes() == b"SOURCE"
    assert str(tooldir / "a.tool") in read_text(tooldir / "a.txf")


def test_source_db_beside_the_old_file_is_copied(tooldir: Path) -> None:
    txf = make_txf(tooldir / "src.txf")
    assert txf.write(str(tooldir / "b.txf"), tool_db="") is None
    assert (tooldir / "b.tool").read_bytes() == b"SOURCE"


def test_own_db_is_kept(tooldir: Path) -> None:
    txf = make_txf(tooldir / "src.txf", tooldir / "src.tool")
    assert txf.write() is None
    assert (tooldir / "src.tool").read_bytes() == b"SOURCE"


def test_template_without_source_db(tooldir: Path) -> None:
    txf = make_txf(tooldir / "nodb.txf")
    template = str(tooldir / "template.cnf")
    assert txf.write(str(tooldir / "b.txf"), tool_db=template) is None
    assert (tooldir / "b.tool").read_bytes() == b"TEMPLATE"
    assert "ExportFile" not in read_text(tooldir / "b.txf")


def test_auto_without_installation_returns_missing_db(
    tooldir: Path, no_tebis: None
) -> None:
    txf = make_txf(tooldir / "nodb.txf", tooldir / "missing.tool")
    missing = txf.write(str(tooldir / "c.txf"))
    assert missing == tooldir / "c.tool"
    assert not (tooldir / "c.tool").exists()
    assert "ExportFile" not in read_text(tooldir / "c.txf")


def test_missing_template_raises_before_writing(tooldir: Path) -> None:
    txf = make_txf(tooldir / "nodb.txf")
    with pytest.raises(tebistxf.ToolDbMissingError):
        txf.write(str(tooldir / "d.txf"), tool_db=str(tooldir / "none.cnf"))
    assert not (tooldir / "d.txf").exists()
    assert txf.fname == tooldir / "nodb.txf"


def test_auto_takes_found_installation(
    tooldir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    txf = make_txf(tooldir / "nodb.txf")
    template = str(tooldir / "template.cnf")
    monkeypatch.setattr(tebistxf, "find_tool_db_template", lambda: template)
    assert txf.write(str(tooldir / "e.txf")) is None
    assert (tooldir / "e.tool").read_bytes() == b"TEMPLATE"


def test_other_types_get_no_db(tooldir: Path) -> None:
    txf = make_txf(tooldir / "job.txf", typ="Job")
    none = str(tooldir / "none.cnf")
    assert txf.write(str(tooldir / "f.txf"), tool_db=none) is None
    assert not (tooldir / "f.tool").exists()


def test_find_newest_tebis_installation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for version in ("Tebis V4.0", "Tebis V4.1", "Tebis V3.5"):
        tdir = tmp_path / "Tebis_AG" / version / "templates"
        tdir.mkdir(parents=True)
        (tdir / "database.cnf").write_bytes(b"")
    for var in ("ProgramW6432", "ProgramFiles(x86)"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    assert tebistxf.find_tool_db_template() == (
        tmp_path / "Tebis_AG" / "Tebis V4.1" / "templates" / "database.cnf"
    )
    monkeypatch.delenv("ProgramFiles")
    assert tebistxf.find_tool_db_template() is None


def test_provide_tool_db(tooldir: Path, no_tebis: None) -> None:
    dst = str(tooldir / "g.tool")
    template = str(tooldir / "template.cnf")
    assert tebistxf.provide_tool_db(dst, template=template) is None
    assert (tooldir / "g.tool").read_bytes() == b"TEMPLATE"
    assert tebistxf.provide_tool_db(dst, source=dst) is None
    missing = str(tooldir / "h.tool")
    assert tebistxf.provide_tool_db(missing) == tooldir / "h.tool"
    with pytest.raises(tebistxf.ToolDbMissingError):
        tebistxf.provide_tool_db(dst, template=str(tooldir / "none.cnf"))
    assert (tooldir / "g.tool").exists()


def test_missing_tool_db_lines() -> None:
    lines = tebistxf.missing_tool_db_lines("x.tool", "set it here")
    assert "-> x.tool" in lines
    assert lines[-1] == "   set it here."


def test_new_child_comes_last_after_deletions() -> None:
    folder = tebistxf.Folder(name="folder")
    for name in "abcd":
        folder.setchild(name, tebistxf.Part("Tool"))
    folder.deletechild("a")
    folder.deletechild("b")
    folder.setchild("new", tebistxf.Part("Tool"))
    assert [c.name for c in folder.getchildren()] == ["c", "d", "new"]

    updated = tebistxf.Folder()
    updated.updatechildren(folder)
    updated.setchild("newer", tebistxf.Part("Tool"))
    assert [c.name for c in updated.getchildren()][-2:] == ["new", "newer"]
