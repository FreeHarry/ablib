"""Tests for :mod:`ablib.ui.pathdialog`."""

import os
import subprocess
from pathlib import Path

import pytest
import wx

from ablib.ui import pathdialog, scaling
from ablib.ui.pathdialog import linkdialog, pathctrl, pathdata
from ablib.ui.pathdialog.pathdialog import DEFAULT_OPTIONS
from tests.ui.conftest import pump


def names(dlg: pathdialog.PathDialog) -> list[str]:
    return sorted(info.base for info in dlg.main_list.get_all_data())


def test_pathdialog(frame: wx.Frame, tmp_path: Path) -> None:
    (tmp_path / "subdir").mkdir()
    for name in ("file.txt", "file.csv", ".hidden"):
        (tmp_path / name).write_text("test", encoding="utf-8")
    if os.name == "nt":  # a leading dot hides files only on POSIX
        cmd = ["attrib", "+h", str(tmp_path / ".hidden")]
        subprocess.run(cmd, check=True)
    config = {}
    dlg = pathdialog.PathDialog(
        frame,
        "Path dialog",
        str(tmp_path),
        wildcard="Text|*.txt|All files|*",
        style=pathdialog.OPEN | pathdialog.MULTIPLE,
        config=config,
    )
    wx.Yield()
    assert names(dlg) == ["file.txt", "subdir"]
    dlg.set_filter_index(1)
    wx.Yield()
    assert names(dlg) == ["file.csv", "file.txt", "subdir"]

    # Drives and special folders
    dlg.set_current_dir(None)
    assert dlg.main_list.GetItemCount()
    assert dlg.list2.GetItemCount()

    dlg.close_dialog()
    assert config["view_style"] == wx.LC_REPORT
    assert str(tmp_path) in config["path_mru"]


def test_side_width(frame: wx.Frame, tmp_path: Path) -> None:
    config = {}
    dlg = pathdialog.PathDialog(frame, default_dir=tmp_path, config=config)
    default = dlg.splitter.GetSashPosition()
    assert dlg.ToDIP(default) == DEFAULT_OPTIONS["side_width"]
    dlg.splitter.SetSashPosition(default + 60)
    dlg.close_dialog()
    assert config["side_width"] == dlg.ToDIP(default + 60)

    # The width is restored and kept, if the dialog is resized
    dlg = pathdialog.PathDialog(frame, default_dir=tmp_path, config=config)
    dlg.Show()
    wx.Yield()
    assert dlg.splitter.GetSashPosition() == default + 60
    assert dlg.side_panel.GetSize().width == default + 60
    width, height = dlg.GetSize()
    dlg.SetSize(wx.Size(width + 100, height + 50))
    wx.Yield()
    assert dlg.splitter.GetSashPosition() == default + 60
    dlg.close_dialog()


def test_side_width_limits(frame: wx.Frame, tmp_path: Path) -> None:
    for width in (1, 100_000):
        config = {"side_width": width}
        dlg = pathdialog.PathDialog(frame, default_dir=tmp_path, config=config)
        minimum = dlg.splitter.GetMinimumPaneSize()
        assert dlg.splitter.IsSplit()
        assert dlg.side_panel.GetSize().width >= minimum
        assert dlg.list_panel.GetSize().width >= minimum
        dlg.close_dialog()


def test_rename_no_overwrite(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    buf = pathdata.DataBuffer()
    info = pathdata.PathInfo.from_path(str(tmp_path / "a.txt"), buf)
    assert info.rename("b.txt")  # error message
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "b"
    assert info.rename("c.txt") is None
    assert (tmp_path / "c.txt").read_text(encoding="utf-8") == "a"


def test_rename_does_not_move(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    buf = pathdata.DataBuffer()
    info = pathdata.PathInfo.from_path(tmp_path / "a.txt", buf)
    assert info.rename("sub/a.txt")  # error message
    assert (tmp_path / "a.txt").exists()


def test_links(frame: wx.Frame) -> None:
    parse = pathdialog.parse_link
    assert parse(["name", "/a|b.txt"]) == ["name", "/a|b.txt"]
    assert parse(("", "/x/docs")) == ["docs", "/x/docs"]
    # Formats of older versions
    assert parse("1|name|/a|b.txt") == ["name", "/a|b.txt"]
    assert parse((0, "a|b", "/x")) == ["a|b", "/x"]
    assert parse("3|./sub|./sub") == ["./sub", "./sub"]
    assert parse([3, "./sub", ""]) == ["./sub", "./sub"]
    # Invalid links
    assert parse("3") is None
    assert parse(["x", "a", "b"]) is None
    assert parse(["name", ""]) is None

    config = {"link_mru": ["0|srv|/srv", [1, "a|b.txt", "/d/a|b.txt"], "bad"]}
    dlg = pathdialog.PathDialog(frame, config=config)
    assert dlg.list3.GetItemCount() == 2
    assert dlg.list3.GetItemText(1) == "a|b.txt"
    dlg.close_dialog()
    assert config["link_mru"] == [["srv", "/srv"], ["a|b.txt", "/d/a|b.txt"]]
    # The saved links can be loaded again
    dlg = pathdialog.PathDialog(frame, config=config)
    assert dlg.list3.GetItemCount() == 2
    dlg.close_dialog()


def test_link_dialog(frame: wx.Frame) -> None:
    dlg = linkdialog.LinkDialog(frame, "Link", curdir="/srv")
    dlg.set_origin("/srv/docs")
    assert dlg.get_link() == ["docs", "/srv/docs"]
    dlg.name_ctrl.SetValue("my docs")
    dlg.set_origin("../docs")  # the name is kept
    assert dlg.get_link() == ["my docs", "../docs"]
    dlg.Destroy()

    root = Path.cwd().anchor
    assert linkdialog.is_absolute(root + "x")
    assert linkdialog.is_absolute("~/x")
    assert not linkdialog.is_absolute("x/*/y")
    assert linkdialog.describe("") == ""
    assert linkdialog.describe("x") != linkdialog.describe(root)


def test_create_and_open_links(
    frame: wx.Frame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "file.txt").write_text("test", encoding="utf-8")
    dlg = pathdialog.PathDialog(
        frame,
        default_dir=str(tmp_path),
        config={"link_mru": [[f"link{i}", "/"] for i in range(12)]},
    )
    # The link dialog is replaced by its result
    answers = []
    monkeypatch.setattr(
        dlg,
        "_PathDialog__link_dialog",
        lambda title, name="", origin="": answers.pop(0),
    )

    # Create: absolute and relative links in one way
    answers += [["sub", str(tmp_path / "sub")], ["rel", "sub"], None]
    dlg.create_link()
    dlg.create_link()
    dlg.create_link()  # cancelled
    assert len(dlg.links) == 14
    assert dlg.links[12:] == [["sub", str(tmp_path / "sub")], ["rel", "sub"]]
    # The new link is selected (and scrolled into view)
    assert dlg.get_selection_ids(dlg.list3) == [13]
    assert dlg.list3.GetItemText(13) == "rel"
    assert "sub" in dlg.get_link_tooltip(13)

    # Icons: relative, dir, missing
    assert dlg.get_link_icon("sub") == pathdata.IMG_RELATIVE
    assert dlg.get_link_icon(str(tmp_path / "sub")) == pathdata.IMG_FOLDER
    assert dlg.get_link_icon(str(tmp_path / "missing")) == pathdata.IMG_MISSING

    # Edit: the same link becomes absolute
    answers.append(["file", str(tmp_path / "file.txt")])
    dlg.edit_link(None, 13)
    assert dlg.links[13] == ["file", str(tmp_path / "file.txt")]
    answers.append(["rel", "sub"])
    dlg.edit_link(None, 13)

    # Open: the kind is evaluated from the origin
    dlg.open_link(12)
    assert dlg.get_directory() == tmp_path / "sub"
    dlg.set_current_dir(str(tmp_path))
    dlg.open_link(13)  # relative to the current dir
    assert dlg.get_directory() == tmp_path / "sub"

    # Add an item of the file list
    dlg.set_current_dir(str(tmp_path))
    indices = dlg.set_selection_by_name(dlg.main_list, ["file.txt"])
    assert indices is not None
    index = indices[0]
    answers.append(["file.txt", str(tmp_path / "file.txt")])
    dlg.add_path_to_links(None, index)
    assert dlg.links[-1] == ["file.txt", str(tmp_path / "file.txt")]

    # Options button
    state = dlg.opt["expand_options"]
    dlg.expand_options(state=not state)
    assert dlg.button3.GetValue() == (not state)
    dlg.close_dialog()


def test_file_dialog_interface(frame: wx.Frame, tmp_path: Path) -> None:
    (tmp_path / "file.txt").write_text("test", encoding="utf-8")
    (tmp_path / "file.csv").write_text("test", encoding="utf-8")
    dlg = pathdialog.PathDialog(
        frame, default_dir=str(tmp_path), style=pathdialog.SAVE, config={}
    )
    dlg.set_path(str(tmp_path / "out.txt"))
    assert dlg.get_path() == tmp_path / "out.txt"
    assert dlg.get_paths() == [tmp_path / "out.txt"]

    dlg.set_wildcard("Text|*.txt|All|*")
    assert dlg.get_wildcard() == "Text|*.txt|All|*"
    assert dlg.cb2.GetCount() == 2
    assert dlg.get_filename() == "out.txt"
    assert names(dlg) == ["file.txt"]

    # A typed name is kept, if the filter changes
    dlg.cb1.SetValue("typed.csv")
    dlg.set_filter_index(1)
    assert dlg.get_filename() == "typed.csv"
    dlg.close_dialog()


def test_filter_patterns_with_spaces(frame: wx.Frame, tmp_path: Path) -> None:
    for name in ("a.txt", "b.csv", "c.py"):
        (tmp_path / name).write_text("test", encoding="utf-8")
    dlg = pathdialog.PathDialog(frame, default_dir=str(tmp_path), config={})
    dlg.set_filter("*.txt; *.csv")
    assert names(dlg) == ["a.txt", "b.csv"]
    dlg.close_dialog()


def test_filename_of_same_index_in_other_dir(
    frame: wx.Frame, tmp_path: Path
) -> None:
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{name}.txt").write_text("test", encoding="utf-8")
    dlg = pathdialog.PathDialog(frame, default_dir=str(tmp_path), config={})
    for name in ("a", "b"):
        dlg.set_current_dir(tmp_path / name)
        dlg.set_selection_by_name(dlg.main_list, [f"{name}.txt"])
        wx.Yield()
        assert dlg.get_filename() == f"{name}.txt"
    dlg.close_dialog()


def test_insert_paths_into_missing_dir(
    frame: wx.Frame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "gone").mkdir()
    dlg = pathdialog.PathDialog(
        frame, default_dir=str(tmp_path / "gone"), config={}
    )
    errors = []
    monkeypatch.setattr(dlg, "show_error", errors.append)
    (tmp_path / "gone").rmdir()
    dlg.insert_paths(None, [tmp_path / "file.txt"])
    assert len(errors) == 1
    dlg.close_dialog()


def test_copy_path_ignores_drives(
    frame: wx.Frame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    texts = []
    monkeypatch.setattr(pathctrl.clipboard, "set_text", texts.append)
    ctrl = pathctrl.PathCtrl(frame, path=str(tmp_path))
    ctrl.copy_path_to_clipboard()
    ctrl.set_path(None)
    ctrl.copy_path_to_clipboard()
    assert texts == [str(tmp_path)]
    ctrl.Destroy()


def test_view_styles(frame: wx.Frame, tmp_path: Path) -> None:
    (tmp_path / "file.txt").write_text("test", encoding="utf-8")
    for style in (wx.LC_ICON, wx.LC_LIST, wx.LC_REPORT):
        config = {"view_style": style}
        dlg = pathdialog.PathDialog(
            frame, default_dir=str(tmp_path), config=config
        )
        for other in (wx.LC_ICON, wx.LC_LIST, wx.LC_REPORT):
            dlg.main_list.set_view_style(other)
            dlg.set_current_dir(None)
            dlg.set_current_dir(str(tmp_path))
            assert dlg.main_list.GetItemCount() == 1
        dlg.close_dialog()

    # The link list shows small icons in every view of the file list
    dlg = pathdialog.PathDialog(frame, default_dir=str(tmp_path), config={})
    dlg.main_list.set_view_style(wx.LC_ICON)
    path = str(tmp_path / "file.txt")
    index = dlg.get_link_icon(path)
    small = dlg.buf.get_icon_and_ftype(path, dlg.small_icon_size)[1]
    assert index == small
    imglist = dlg.list3.GetImageList(wx.IMAGE_LIST_SMALL)
    assert index < imglist.GetImageCount()
    assert imglist.GetSize(index) == dlg.small_icon_size
    dlg.close_dialog()


def test_icons_follow_the_font(
    frame: wx.Frame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def icon_size(base: int = 16) -> wx.Size:
        return wx.Size(base * 2, base * 2)

    monkeypatch.setattr(scaling, "icon_size", icon_size)
    dlg = pathdialog.PathDialog(frame, default_dir=str(tmp_path), config={})
    assert dlg.small_icon_size == dlg.FromDIP(wx.Size(32, 32))
    for style, base in ((wx.LC_ICON, 64), (wx.LC_LIST, 32)):
        dlg.main_list.set_view_style(style)
        assert dlg.buf.size == dlg.FromDIP(wx.Size(base, base))
    dlg.close_dialog()


def test_column_click_sorts(frame: wx.Frame, tmp_path: Path) -> None:
    for name, size in (("a.txt", 2), ("b.txt", 3), ("c.txt", 1)):
        (tmp_path / name).write_text("x" * size, encoding="utf-8")
    dlg = pathdialog.PathDialog(frame, default_dir=str(tmp_path), config={})
    lst = dlg.main_list

    def click(col: int) -> str:
        evt = wx.ListEvent(wx.wxEVT_LIST_COL_CLICK, lst.GetId())
        evt.SetColumn(col)
        lst.ProcessEvent(evt)
        return "".join(info.base[0] for info in lst.get_all_data())

    lst.sort_list_items(0)
    assert click(2) == "cab"
    assert click(2) == "bac"
    # Another column keeps its last direction and toggles it
    assert click(0) == "cba"
    assert click(2) == "cab"

    # The sort state survives a reload
    dlg.reload_current_dir()
    assert click(2) == "bac"
    lst.sort_list_items(0)
    dlg.close_dialog()


def test_file_list(frame: wx.Frame, tmp_path: Path) -> None:
    for name in ("a.txt", "b.txt", "c.txt"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    dlg = pathdialog.PathDialog(
        frame,
        default_dir=str(tmp_path),
        style=pathdialog.OPEN | pathdialog.MULTIPLE,
        config={},
    )
    lst = dlg.main_list
    assert [info.base for info in lst.get_all_data()] == [
        "a.txt",
        "b.txt",
        "c.txt",
    ]
    assert lst.get_data_from_index(1).base == "b.txt"

    # The selection and the focus are kept, if the sort order changes
    dlg.set_selection_by_name(lst, ["a.txt", "b.txt"])
    lst.SetItemState(0, wx.LIST_STATE_FOCUSED, wx.LIST_STATE_FOCUSED)
    lst.sort_list_items(0, reverse=True)
    assert [info.base for info in lst.get_all_data()] == [
        "c.txt",
        "b.txt",
        "a.txt",
    ]
    assert dlg.get_selection_ids(lst) == [1, 2]
    assert sorted(info.base for info in lst.find_data()) == ["a.txt", "b.txt"]
    assert lst.GetFocusedItem() == 2
    lst.sort_list_items(0)

    # Append and remove items
    info = pathdata.PathInfo.from_path(str(tmp_path / "a.txt"), dlg.buf)
    assert lst.append_data(info) == 3
    assert lst.GetItemCount() == 4
    lst.delete_items([0, 3])
    assert [info.base for info in lst.get_all_data()] == ["b.txt", "c.txt"]
    assert lst.GetItemCount() == 2
    assert lst.get_view_style() == wx.LC_REPORT
    dlg.close_dialog()


def labels(ctrl: pathctrl.PathCtrl) -> list[str]:
    return [ctrl.buttons[i][0].GetLabel() for i in sorted(ctrl.buttons)]


def test_path_buttons(frame: wx.Frame, tmp_path: Path) -> None:
    (tmp_path / "ab" / "c").mkdir(parents=True)
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "f.txt").write_text("f", encoding="utf-8")
    ctrl = pathctrl.PathCtrl(frame, path=str(tmp_path / "ab" / "c"))
    assert ctrl.get_path() == tmp_path / "ab" / "c"
    # A parent of the last path keeps the buttons after it
    ctrl.set_path(tmp_path / "ab")
    assert labels(ctrl)[-2:] == ["ab", "c"]
    assert ctrl.get_path() == tmp_path / "ab"
    # 'a' is no parent of 'ab'; a file shows its dir
    ctrl.set_path(str(tmp_path / "a" / "f.txt"))
    assert labels(ctrl) == list((tmp_path / "a").parts)
    assert ctrl.get_path() == tmp_path / "a"
    assert ctrl.get_pathlist()[0] == str(tmp_path / "a")
    ctrl.Destroy()


def test_path_buttons_relative(
    frame: wx.Frame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    ctrl = pathctrl.PathCtrl(frame, path="")
    assert ctrl.get_path() == tmp_path
    assert labels(ctrl) == list(tmp_path.parts)
    ctrl.Destroy()


def test_drive_info(tmp_path: Path) -> None:
    info = pathdata.DriveInfo(tmp_path, "fictional")
    assert info.path == tmp_path
    label = tmp_path.drive or tmp_path
    assert info.base.startswith(f"{label} (")
    assert info.tsize_i > 0
    missing = pathdata.DriveInfo(str(tmp_path / "missing"), "fictional")
    label = tmp_path.drive or tmp_path / "missing"
    assert missing.base == f"{label} ()"


def test_path_button_shows_ampersand(frame: wx.Frame, tmp_path: Path) -> None:
    path = tmp_path / "R&D"
    path.mkdir()
    ctrl = pathctrl.PathCtrl(frame, path=path)
    button = ctrl.buttons[len(path.parts) - 1][0]
    assert button.GetLabelText() == "R&D"


def test_unreadable_dir_shows_its_parent(
    frame: wx.Frame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "sub"
    path.mkdir()
    dlg = pathdialog.PathDialog(frame, default_dir=path, config={})
    scandir = os.scandir

    def denied(dname: Path) -> object:
        if dname == path:
            raise PermissionError("denied")
        return scandir(dname)

    shown = []

    def show_info(msg: str) -> None:
        shown.append(msg)
        if len(shown) > 3:  # end an endless loop
            monkeypatch.setattr(dlg, "set_current_dir", lambda *args: None)

    monkeypatch.setattr(os, "scandir", denied)
    monkeypatch.setattr(dlg, "show_info", show_info)
    dlg.reload_current_dir()
    assert pump(lambda: dlg.cur_dir == tmp_path)
    assert shown == ["denied"]
    dlg.close_dialog()
