"""Tests for the user actions in :mod:`ablib.ui.pathdialog`."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import wx

from ablib import ospath
from ablib.ui import pathdialog
from ablib.ui.pathdialog import linkdialog, pathctrl, pathdata
from ablib.ui.pathdialog import pathdialog as module
from tests.ui.conftest import click, fake_event, gone, modal, private, pump

type MakeDialog = Callable[..., pathdialog.PathDialog]

MULTIPLE = pathdialog.OPEN | pathdialog.MULTIPLE


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "folder"
    (path / "sub").mkdir(parents=True)
    for name in ("a.txt", "b.txt", "c.csv"):
        (path / name).write_text(name, encoding="utf-8")
    return path


@pytest.fixture
def boxes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the messages of message boxes; questions get a "No"."""
    messages: list[str] = []

    def show(msg: str, title: str, style: int, parent: wx.Window) -> int:
        messages.append(msg)
        return wx.NO if style & wx.YES_NO else wx.OK

    monkeypatch.setattr(wx, "MessageBox", show)
    return messages


@pytest.fixture
def make(frame: wx.Frame, folder: Path, boxes: list[str]) -> MakeDialog:
    def create(
        config: dict[str, Any] | None = None,
        default_dir: Path | None = folder,
        message: str = "Open",
        style: int = pathdialog.OPEN,
    ) -> pathdialog.PathDialog:
        # Files are copied by the own dialog, also on Windows
        config = {"own_copy_dialog": True} | (config or {})
        return pathdialog.PathDialog(
            frame, message, default_dir, style=style, config=config
        )

    return create


class Menus:
    """Popup menus: records the labels and chooses an item."""

    def __init__(self) -> None:
        self.choice = ""
        self.enabled: dict[str, bool] = {}

    def popup(self, win: wx.Window, menu: wx.Menu, pos: object) -> bool:
        items = {item.GetItemLabelText(): item for item in menu.GetMenuItems()}
        items.pop("", None)  # separators
        self.enabled = {name: item.IsEnabled() for name, item in items.items()}
        if self.choice:
            evt = wx.CommandEvent(wx.wxEVT_MENU, items[self.choice].GetId())
            win.GetEventHandler().ProcessEvent(evt)
        return True


@pytest.fixture
def menus(monkeypatch: pytest.MonkeyPatch) -> Menus:
    result = Menus()
    monkeypatch.setattr(
        wx.Window, "PopupMenu", lambda win, *args: result.popup(win, *args)
    )
    return result


@pytest.fixture
def clip(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace the file clipboard."""
    data: dict[str, Any] = {"paths": [], "cut": False}

    def set_paths(paths: list[Path], cut: bool = False) -> None:
        data.update(paths=list(paths), cut=cut)

    monkeypatch.setattr(module.clipboard, "set_paths", set_paths)
    monkeypatch.setattr(module.clipboard, "get_paths", lambda: data["paths"])
    monkeypatch.setattr(module.clipboard, "is_cut", lambda paths: data["cut"])
    return data


def is_closed(dlg: pathdialog.PathDialog) -> bool:
    """Return `True` if the dialog is closed; that takes some events."""
    return pump(lambda: gone(dlg), timeout=0.2)


def names(dlg: pathdialog.PathDialog) -> list[str]:
    return sorted(info.base for info in dlg.main_list.get_all_data())


def select(dlg: pathdialog.PathDialog, *labels: str) -> int:
    """Select only these items; return the index of the first one."""
    dlg.main_list.set_select_all(False)
    indices = dlg.set_selection_by_name(dlg.main_list, labels)
    assert indices is not None
    assert len(indices) == len(labels)
    return indices[0]


def activate(dlg: pathdialog.PathDialog, name: str) -> None:
    evt = fake_event(wx.ListEvent, GetIndex=select(dlg, name))
    private(dlg, "list1_activate")(evt)


def press(
    dlg: pathdialog.PathDialog, handler: str, key: int, ctrl: bool = False
) -> None:
    evt = fake_event(wx.KeyEvent, GetKeyCode=key, ControlDown=ctrl)
    private(dlg, handler)(evt)


def enter(dlg: pathdialog.PathDialog, text: str) -> None:
    dlg.set_filename(text)
    private(dlg, "combo_text_enter")(
        fake_event(wx.CommandEvent, GetString=text)
    )


# ============================================================================ #
# Position


@pytest.mark.parametrize("pos", [(-8, 100), (40, -3), (40, 30)])
def test_visible_geometry_is_restored(
    make: MakeDialog, pos: tuple[int, int]
) -> None:
    dlg = make(config={"pos_size": (pos, (790, 590))})
    assert dlg.GetPosition() == pos
    assert dlg.GetSize() == (790, 590)


@pytest.mark.parametrize("pos", [(90000, 0), (40, -100)])
def test_lost_geometry_is_not_restored(
    make: MakeDialog, pos: tuple[int, int]
) -> None:
    dlg = make(config={"pos_size": (pos, (790, 590))})
    assert dlg.GetPosition() != pos
    assert dlg.GetSize() != (790, 590)


# ============================================================================ #
# Choose with Ok


def test_activated_dir_is_opened(make: MakeDialog, folder: Path) -> None:
    dlg = make()
    activate(dlg, "sub")
    assert dlg.get_directory() == folder / "sub"


def test_activated_file_is_chosen(make: MakeDialog, folder: Path) -> None:
    config: dict[str, Any] = {}
    dlg = pathdialog.PathDialog(None, default_dir=folder, config=config)

    def choose() -> None:
        dlg.set_filename("a.txt")
        activate(dlg, "a.txt")

    assert modal(dlg, choose) == wx.ID_OK
    assert dlg.get_path() == folder / "a.txt"
    assert config["file_mru"] == [str(folder / "a.txt")]


def test_activated_file_is_missing(
    make: MakeDialog, folder: Path, boxes: list[str]
) -> None:
    dlg = make()
    (folder / "a.txt").unlink()
    activate(dlg, "a.txt")
    assert len(boxes) == 1
    assert not is_closed(dlg)


@pytest.mark.parametrize("name", ["", "a|b", "a?.txt", "*"])
def test_invalid_names_keep_the_dialog_open(
    make: MakeDialog, name: str
) -> None:
    dlg = make(style=pathdialog.SAVE)
    dlg.set_filename(name)
    click(dlg.button1)
    assert not is_closed(dlg)


def test_overwriting_is_asked(
    make: MakeDialog, monkeypatch: pytest.MonkeyPatch, boxes: list[str]
) -> None:
    dlg = make(style=pathdialog.SAVE | pathdialog.OVERWRITE_PROMPT)
    dlg.set_filename("a.txt")
    click(dlg.button1)
    assert len(boxes) == 1
    assert "a.txt" in boxes[0]
    assert not is_closed(dlg)
    monkeypatch.setattr(wx, "MessageBox", lambda *args: wx.YES)
    click(dlg.button1)
    assert is_closed(dlg)


def test_new_file_is_saved_without_question(
    make: MakeDialog, boxes: list[str]
) -> None:
    dlg = make(style=pathdialog.SAVE | pathdialog.OVERWRITE_PROMPT)
    dlg.set_filename("new.txt")
    click(dlg.button1)
    assert boxes == []
    assert is_closed(dlg)


def test_change_dir(
    make: MakeDialog,
    folder: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)  # restored after the test
    dlg = make(style=pathdialog.OPEN | pathdialog.CHANGE_DIR)
    dlg.set_filename("a.txt")
    click(dlg.button1)
    assert Path.cwd() == folder


def test_cancel_button(make: MakeDialog) -> None:
    dlg = make()
    assert modal(dlg, lambda: click(dlg.button2)) == wx.ID_CANCEL


# ============================================================================ #
# File name and filter


def test_selected_names_become_the_file_name(make: MakeDialog) -> None:
    dlg = make(style=MULTIPLE)
    select(dlg, "a.txt", "b.txt", "sub")  # dirs can't be chosen
    private(dlg, "list1_cache_hint")(fake_event(wx.ListEvent))
    assert sorted(dlg.get_filenames()) == ["a.txt", "b.txt"]
    paths = dlg.get_paths()
    assert paths is not None
    assert len(paths) == 2


def test_dirs_can_be_chosen(make: MakeDialog, folder: Path) -> None:
    dlg = make(style=pathdialog.OPEN | pathdialog.RETURN_DIRS)
    select(dlg, "sub")
    private(dlg, "list1_cache_hint")(fake_event(wx.ListEvent))
    assert dlg.get_path() == folder / "sub"


def test_entered_pattern_filters(make: MakeDialog) -> None:
    dlg = make()
    enter(dlg, "*.csv")
    assert names(dlg) == ["c.csv", "sub"]
    # Choosing a filter removes the pattern
    private(dlg, "filter_change")(fake_event(wx.CommandEvent, GetSelection=0))
    assert dlg.get_filename() == ""
    assert names(dlg) == ["a.txt", "b.txt", "c.csv", "sub"]


def test_entered_dir_is_opened(make: MakeDialog, folder: Path) -> None:
    dlg = make()
    enter(dlg, f".{os.sep}sub")
    assert dlg.get_directory() == folder / "sub"
    assert dlg.get_filename() == ""
    enter(dlg, str(folder))
    assert dlg.get_directory() == folder


def test_entered_file_is_selected(make: MakeDialog, folder: Path) -> None:
    dlg = make(default_dir=folder / "sub")
    enter(dlg, str(folder / "b.txt"))
    assert dlg.get_directory() == folder
    assert dlg.get_selection_names(dlg.main_list) == ["b.txt"]
    assert not is_closed(dlg)


def test_entered_path_without_dir(
    make: MakeDialog, folder: Path, boxes: list[str]
) -> None:
    dlg = make()
    enter(dlg, str(folder / "missing" / "a.txt"))
    assert len(boxes) == 1
    assert dlg.get_directory() == folder
    enter(dlg, "  ")
    assert not is_closed(dlg)


def test_entered_new_file_is_accepted(make: MakeDialog, folder: Path) -> None:
    dlg = make(style=pathdialog.SAVE)

    def check() -> None:
        enter(dlg, str(folder / "sub" / "new.txt"))

    assert modal(dlg, check) == wx.ID_OK
    assert dlg.get_path() == folder / "sub" / "new.txt"


def test_last_file_is_shown(make: MakeDialog, folder: Path) -> None:
    path = str(folder / "b.txt")
    dlg = make(default_dir=folder / "sub", config={"file_mru": [path]})
    assert dlg.cb1.GetStrings() == [path]
    private(dlg, "combo_selection_change")(
        fake_event(wx.CommandEvent, GetString=path)
    )
    assert dlg.get_directory() == folder
    assert dlg.get_selection_names(dlg.main_list) == ["b.txt"]


def test_title(make: MakeDialog) -> None:
    dlg = make(message="Open samples")
    assert dlg.get_message() == "Open samples"
    dlg.set_message("Save samples")
    assert dlg.get_message() == "Save samples"
    assert dlg.get_filter_index() == 0


# ============================================================================ #
# Options


def test_only_dirs_option(make: MakeDialog) -> None:
    dlg = make()
    click(dlg.checkb3, wx.wxEVT_CHECKBOX, 1)
    assert names(dlg) == ["sub"]
    click(dlg.checkb3, wx.wxEVT_CHECKBOX, 0)
    assert "a.txt" in names(dlg)


def test_only_dirs_style_is_fixed(make: MakeDialog) -> None:
    dlg = make(style=pathdialog.RETURN_DIRS | pathdialog.SHOW_ONLY_DIRS)
    assert names(dlg) == ["sub"]
    assert not dlg.checkb3.IsEnabled()


@pytest.mark.skipif(os.name == "nt", reason="dots hide files only on POSIX")
def test_hidden_files_option(make: MakeDialog, folder: Path) -> None:
    (folder / ".hidden").touch()
    dlg = make()
    assert ".hidden" not in names(dlg)
    click(dlg.checkb2, wx.wxEVT_CHECKBOX, 1)
    assert ".hidden" in names(dlg)


def test_options_are_saved(make: MakeDialog, folder: Path) -> None:
    config: dict[str, Any] = {}
    dlg = pathdialog.PathDialog(None, default_dir=folder, config=config)
    for checkbox in (dlg.checkb1, dlg.checkb2, dlg.checkb4):
        click(checkbox, wx.wxEVT_CHECKBOX, 1)
    click(dlg.button3, wx.wxEVT_TOGGLEBUTTON, 1)
    dlg.close_dialog()
    for key in (
        "show_system_files",
        "show_hidden_files",
        "own_copy_dialog",
        "expand_options",
    ):
        assert config[key] is True


@pytest.mark.parametrize(
    ("label", "style"),
    [
        ("Icons", wx.LC_ICON),
        ("List", wx.LC_LIST),
        ("Details", wx.LC_REPORT),
    ],
)
def test_view_menu(
    make: MakeDialog, menus: Menus, label: str, style: int
) -> None:
    dlg = make()
    menus.choice = label
    click(dlg.bmp_button2)
    assert dlg.main_list.get_view_style() == style


# ============================================================================ #
# File list: menus and shortcuts


def popup_item(dlg: pathdialog.PathDialog, name: str) -> None:
    evt = fake_event(
        wx.ListEvent, GetIndex=select(dlg, name), GetPoint=wx.Point(0, 0)
    )
    private(dlg, "list1_popup_item")(evt)


def popup_background(dlg: pathdialog.PathDialog) -> None:
    evt = fake_event(wx.MouseEvent, GetPosition=wx.Point(5, 5000))
    private(dlg, "list1_popup")(evt)


def test_open_by_menu(
    make: MakeDialog,
    menus: Menus,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    boxes: list[str],
) -> None:
    started = []

    def startfile(path: Path, open_with_fallback: bool) -> None:
        started.append(path)
        if path.name == "b.txt":
            raise OSError("no application")

    monkeypatch.setattr(ospath, "startfile", startfile)
    dlg = make()
    menus.choice = "Open here"
    popup_item(dlg, "a.txt")
    assert boxes == []
    popup_item(dlg, "b.txt")
    assert boxes == ["no application"]
    assert started == [folder / "a.txt", folder / "b.txt"]
    popup_item(dlg, "sub")
    assert dlg.get_directory() == folder / "sub"


def test_open_in_file_manager(
    make: MakeDialog,
    menus: Menus,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened = []
    monkeypatch.setattr(ospath, "open_in_file_manager", opened.append)
    dlg = make()
    menus.choice = "Open in file manager"
    popup_item(dlg, "a.txt")
    popup_background(dlg)
    assert opened == [folder / "a.txt", folder]


def test_drives_have_no_file_actions(make: MakeDialog, menus: Menus) -> None:
    dlg = make(default_dir=None)
    evt = fake_event(wx.ListEvent, GetIndex=0, GetPoint=wx.Point(0, 0))
    private(dlg, "list1_popup_item")(evt)
    assert "Open here" in menus.enabled
    assert "Delete" not in menus.enabled
    menus.enabled = {}
    popup_background(dlg)
    assert menus.enabled == {}
    # Nor do the methods anything
    dlg.copy_paths()
    dlg.delete_paths()
    dlg.create_new_folder()
    dlg.insert_paths(None, ["fictional.txt"])
    assert dlg.get_paths() is None


def test_paste_needs_paths(
    make: MakeDialog, menus: Menus, clip: dict[str, Any], folder: Path
) -> None:
    dlg = make()
    popup_background(dlg)
    assert not menus.enabled["Paste"]
    clip["paths"] = [folder / "a.txt"]
    popup_background(dlg)
    assert menus.enabled["Paste"]


def test_copy_and_paste(
    make: MakeDialog, menus: Menus, clip: dict[str, Any], folder: Path
) -> None:
    dlg = make(style=MULTIPLE)
    select(dlg, "a.txt", "b.txt")
    press(dlg, "list1_key", ord("C"), ctrl=True)
    assert clip == {"paths": [folder / "a.txt", folder / "b.txt"], "cut": False}
    dlg.set_current_dir(folder / "sub")
    menus.choice = "Paste"
    popup_background(dlg)
    assert names(dlg) == ["a.txt", "b.txt"]
    selected = dlg.get_selection_names(dlg.main_list)
    assert sorted(selected) == ["a.txt", "b.txt"]
    assert (folder / "a.txt").exists()


def test_cut_and_paste(
    make: MakeDialog, clip: dict[str, Any], folder: Path
) -> None:
    dlg = make()
    select(dlg, "a.txt")
    press(dlg, "list1_key", ord("X"), ctrl=True)
    assert clip["cut"]
    cut = [i.base for i in dlg.main_list.get_all_data() if i.get("cut")]
    assert cut == ["a.txt"]
    dlg.set_current_dir(folder / "sub")
    press(dlg, "list1_key", ord("V"), ctrl=True)
    assert names(dlg) == ["a.txt"]
    assert not (folder / "a.txt").exists()


@pytest.mark.parametrize(
    ("style", "count"), [(MULTIPLE, 4), (pathdialog.OPEN, 0)]
)
def test_select_all_needs_the_multiple_style(
    make: MakeDialog, style: int, count: int
) -> None:
    dlg = make(style=style)
    press(dlg, "list1_key", ord("A"), ctrl=True)
    assert len(dlg.get_selection_objects()) == count


def test_f5_reloads(make: MakeDialog, folder: Path) -> None:
    dlg = make()
    select(dlg, "b.txt")
    (folder / "new.txt").touch()
    press(dlg, "key_all", wx.WXK_F5)
    assert "new.txt" in names(dlg)
    assert dlg.get_selection_names(dlg.main_list) == ["b.txt"]


@pytest.mark.skipif(os.name == "nt", reason="Windows shows its own dialog")
@pytest.mark.parametrize("answer", [wx.ID_YES, wx.ID_NO])
def test_delete(
    make: MakeDialog,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    boxes: list[str],
    answer: int,
) -> None:
    def trash(paths: list[Path], allowundo: bool) -> list[str]:
        assert allowundo
        paths[0].unlink()
        return ["b.txt: denied"]

    monkeypatch.setattr(ospath, "can_trash", lambda: True)
    monkeypatch.setattr(ospath, "trash", trash)
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dlg: answer)
    dlg = make(style=MULTIPLE)
    select(dlg, "a.txt", "b.txt")
    press(dlg, "list1_key", wx.WXK_DELETE)
    is_deleted = answer == wx.ID_YES
    assert (folder / "a.txt").exists() != is_deleted
    # Only really deleted files leave the list
    assert ("a.txt" in names(dlg)) != is_deleted
    assert "b.txt" in names(dlg)
    assert boxes == (["b.txt: denied"] if is_deleted else [])


# ============================================================================ #
# Rename and create


def end_edit(
    dlg: pathdialog.PathDialog, name: str, label: str, cancelled: bool = False
) -> list[bool]:
    """Finish editing the label; return a list with an item if it is vetoed."""
    vetoed: list[bool] = []
    evt = fake_event(
        wx.ListEvent,
        GetIndex=select(dlg, name),
        GetLabel=label,
        IsEditCancelled=cancelled,
    )
    evt.Veto = lambda: vetoed.append(True)
    private(dlg, "list1_edit_label_end")(evt)
    return vetoed


def test_rename(make: MakeDialog, folder: Path) -> None:
    dlg = make()
    assert not end_edit(dlg, "a.txt", "new.txt")
    assert (folder / "new.txt").read_text(encoding="utf-8") == "a.txt"
    assert "new.txt" in names(dlg)


def test_rename_to_existing_name_fails(
    make: MakeDialog, folder: Path, boxes: list[str]
) -> None:
    dlg = make()
    assert end_edit(dlg, "a.txt", "b.txt")
    assert pump(lambda: boxes)
    assert "b.txt" in boxes[0]
    assert (folder / "b.txt").read_text(encoding="utf-8") == "b.txt"


@pytest.mark.parametrize(("label", "cancelled"), [("", False), ("x", True)])
def test_cancelled_rename(
    make: MakeDialog, folder: Path, label: str, cancelled: bool
) -> None:
    dlg = make()
    assert end_edit(dlg, "a.txt", label, cancelled)
    assert (folder / "a.txt").exists()


def test_f2_starts_renaming(
    make: MakeDialog, monkeypatch: pytest.MonkeyPatch
) -> None:
    dlg = make()
    edited = []
    monkeypatch.setattr(dlg.main_list, "EditLabel", edited.append)
    index = select(dlg, "b.txt")
    press(dlg, "list1_key", wx.WXK_F2)
    assert edited == [index]


def test_drives_cant_be_renamed(make: MakeDialog) -> None:
    dlg = make(default_dir=None)
    vetoed = []
    evt = fake_event(wx.ListEvent, GetIndex=0)
    evt.Veto = lambda: vetoed.append(True)
    private(dlg, "list1_edit_label_begin")(evt)
    assert vetoed


def test_create_new_folders(
    make: MakeDialog, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dlg = make()
    edited = []
    monkeypatch.setattr(dlg.main_list, "EditLabel", edited.append)
    click(dlg.bmp_button1)
    click(dlg.bmp_button1)
    assert (folder / "New folder").is_dir()
    assert (folder / "New folder (2)").is_dir()
    assert edited == [4, 5]


def test_create_folder_in_missing_dir(
    make: MakeDialog, folder: Path, boxes: list[str]
) -> None:
    dlg = make(default_dir=folder / "sub")
    (folder / "sub").rmdir()
    dlg.create_new_folder()
    assert len(boxes) == 1


# ============================================================================ #
# Drag and drop


def test_dropped_files_are_inserted(make: MakeDialog, folder: Path) -> None:
    dlg = make(default_dir=folder / "sub")
    target = module.FileDropTarget(dlg)
    assert target.OnDragOver(0, 0, wx.DragCopy) == wx.DragCopy
    target.OnDropFiles(0, 0, [str(folder / "a.txt")])
    assert (folder / "a.txt").exists()
    target.OnDragOver(0, 0, wx.DragMove)
    target.OnDropFiles(0, 0, [str(folder / "b.txt")])
    assert not (folder / "b.txt").exists()
    assert names(dlg) == ["a.txt", "b.txt"]


def test_own_files_cant_be_dropped(make: MakeDialog) -> None:
    dlg = make()
    dlg.drop_source_list1_active = True
    target = module.FileDropTarget(dlg)
    assert target.OnDragOver(0, 0, wx.DragMove) == wx.DragNone


def test_links_are_reordered(
    make: MakeDialog, monkeypatch: pytest.MonkeyPatch
) -> None:
    links = [[name, f"/srv/{name}"] for name in "abc"]
    dlg = make(config={"link_mru": links})
    hit = [0]
    monkeypatch.setattr(dlg.list3, "HitTest", lambda pos: (hit[0], 0))
    target = module.TextDropTarget(dlg, dlg.list3)
    # Text from outside
    assert target.OnDragOver(0, 0, wx.DragMove) == wx.DragNone
    target.OnDropText(0, 0, "text")
    assert [name for name, _origin in dlg.links] == ["a", "b", "c"]

    dlg.drag_link_index = 2
    marked = wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHT)
    assert target.OnDragOver(0, 0, wx.DragMove) == wx.DragMove
    assert dlg.list3.GetItemBackgroundColour(0) == marked
    target.OnLeave()
    assert dlg.list3.GetItemBackgroundColour(0) != marked
    target.OnDropText(0, 0, "2")
    assert [name for name, _origin in dlg.links] == ["c", "a", "b"]
    # Below the last link
    hit[0], dlg.drag_link_index = -1, 0
    target.OnDropText(0, 0, "0")
    assert [name for name, _origin in dlg.links] == ["a", "b", "c"]


# ============================================================================ #
# Links and system folders


def test_system_folder_is_opened(make: MakeDialog, folder: Path) -> None:
    dlg = make()
    dlg.sys_folders = [folder / "sub"]
    private(dlg, "list2_activate")(fake_event(wx.ListEvent, GetIndex=0))
    assert dlg.get_directory() == folder / "sub"


def test_missing_link(make: MakeDialog, folder: Path, boxes: list[str]) -> None:
    missing = str(folder / "missing")
    dlg = make(config={"link_mru": [["gone", missing], ["rel", "missing"]]})
    for index in (0, 1):
        private(dlg, "list3_activate")(fake_event(wx.ListEvent, GetIndex=index))
    assert len(boxes) == 2
    assert dlg.get_directory() == folder


def test_relative_link_without_dir(make: MakeDialog) -> None:
    dlg = make(default_dir=None)
    dlg.open_relative_link("sub")
    assert dlg.get_directory() is None


@pytest.mark.parametrize("answer", [wx.ID_OK, wx.ID_CANCEL])
def test_ambiguous_relative_link(
    make: MakeDialog, monkeypatch: pytest.MonkeyPatch, answer: int
) -> None:
    def choose(dlg: wx.SingleChoiceDialog) -> int:
        dlg.SetSelection(1)
        return answer

    monkeypatch.setattr(wx.SingleChoiceDialog, "ShowModal", choose)
    monkeypatch.setattr(
        wx.SingleChoiceDialog, "GetStringSelection", lambda dlg: "b.txt"
    )
    dlg = make()
    dlg.open_relative_link("*.txt")
    expected = ["b.txt"] if answer == wx.ID_OK else []
    assert dlg.get_selection_names(dlg.main_list) == expected


def test_link_menu(
    make: MakeDialog, menus: Menus, monkeypatch: pytest.MonkeyPatch
) -> None:
    dlg = make(config={"link_mru": [["a", "/srv/a"], ["b", "/srv/b"]]})
    private(dlg, "list3_popup")(
        fake_event(wx.MouseEvent, GetPosition=wx.Point(5, 5000))
    )
    assert menus.enabled == {
        "Create link...": True,
        "Edit link...": False,
        "Delete link": False,
    }
    monkeypatch.setattr(
        dlg, "_PathDialog__link_dialog", lambda title, *link: ["new", "/srv"]
    )
    evt = fake_event(wx.ListEvent, GetIndex=0, GetPoint=wx.Point(0, 0))
    menus.choice = "Edit link..."
    private(dlg, "list3_popup_item")(evt)
    assert dlg.links == [["new", "/srv"], ["b", "/srv/b"]]
    menus.choice = "Delete link"  # the selected one
    private(dlg, "list3_popup_item")(evt)
    assert dlg.links == [["b", "/srv/b"]]
    assert dlg.list3.GetItemCount() == 1


def test_link_shortcuts(
    make: MakeDialog, monkeypatch: pytest.MonkeyPatch
) -> None:
    dlg = make(config={"link_mru": [["a", "/srv/a"], ["b", "/srv/b"]]})
    edited = []
    monkeypatch.setattr(dlg, "edit_link", lambda evt, i: edited.append(i))
    press(dlg, "list3_key", wx.WXK_F2)  # nothing selected
    dlg.update_link_list(select=1)
    press(dlg, "list3_key", wx.WXK_F2)
    assert edited == [1]
    press(dlg, "list3_key", wx.WXK_DELETE)
    assert dlg.links == [["a", "/srv/a"]]


def test_link_tooltip(
    make: MakeDialog, monkeypatch: pytest.MonkeyPatch
) -> None:
    dlg = make(config={"link_mru": [["a", "/srv/a"]]})
    monkeypatch.setattr(dlg.list3, "HitTest", lambda pos: (0, 0))
    for event_type, text in (
        (wx.wxEVT_MOTION, "/srv/a"),
        (wx.wxEVT_LEAVE_WINDOW, ""),
    ):
        evt = fake_event(
            wx.MouseEvent, GetEventType=event_type, GetPosition=wx.Point(0, 0)
        )
        private(dlg, "list3_motion")(evt)
        assert dlg.list3.GetToolTipText().startswith(text)
    assert dlg.list3.GetToolTipText() == ""


def test_add_current_dir_to_links(
    make: MakeDialog,
    menus: Menus,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dlg = make()
    monkeypatch.setattr(
        dlg, "_PathDialog__link_dialog", lambda title, *link: list(link)
    )
    menus.choice = "Add to 'Own links'..."
    popup_background(dlg)
    assert dlg.links == [["folder", str(folder)]]


# ============================================================================ #
# Link dialog


def test_link_dialog_takes_the_current_dir(
    frame: wx.Frame, folder: Path
) -> None:
    dlg = linkdialog.LinkDialog(frame, "Link", curdir=folder)
    click(dlg.curdir_btn)
    assert dlg.get_link() == ["folder", str(folder)]
    assert dlg.info.GetLabel() == "Absolute link"


@pytest.mark.parametrize("answer", [wx.ID_OK, wx.ID_CANCEL])
def test_link_dialog_browses(
    frame: wx.Frame,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    answer: int,
) -> None:
    started = []

    class DirDialog:
        def __init__(self, parent: wx.Window, title: str, path: str) -> None:
            started.append(Path(path))

        def ShowModal(self) -> int:  # noqa: N802 - mirrors the wx API
            return answer

        def GetPath(self) -> str:  # noqa: N802 - mirrors the wx API
            return str(folder)

        def Destroy(self) -> None:  # noqa: N802 - mirrors the wx API
            pass

    monkeypatch.setattr(wx, "DirDialog", DirDialog)
    dlg = linkdialog.LinkDialog(frame, "Link", origin="sub", curdir=folder)
    click(dlg.browse_btn)
    assert started == [folder / "sub"]
    chosen = str(folder) if answer == wx.ID_OK else "sub"
    assert dlg.get_link()[1] == chosen


def test_link_dialog_needs_an_origin(
    frame: wx.Frame, folder: Path, boxes: list[str]
) -> None:
    dlg = linkdialog.LinkDialog(frame, "Link")
    button = dlg.FindWindow(wx.ID_OK)

    def confirm() -> None:
        click(button)
        assert len(boxes) == 1
        dlg.origin_ctrl.SetValue(str(folder))
        click(button)

    assert modal(dlg, confirm) == wx.ID_OK
    assert dlg.get_link() == ["folder", str(folder)]


# ============================================================================ #
# Path control


@pytest.fixture
def ctrl(frame: wx.Frame, folder: Path) -> pathctrl.PathCtrl:
    return pathctrl.PathCtrl(frame, path=folder / "sub")


def test_path_button_opens_its_path(
    ctrl: pathctrl.PathCtrl, folder: Path
) -> None:
    received = []
    ctrl.Bind(
        pathctrl.EVT_BUTTON_PATH, lambda evt: received.append(evt.get_path())
    )
    private(ctrl, "pressed_path_button")(
        fake_event(wx.MouseEvent), len(folder.parts) - 1
    )
    click(ctrl.button_home)
    assert received == [folder, None]


def test_dragging_isnt_a_click(ctrl: pathctrl.PathCtrl, folder: Path) -> None:
    ctrl.scrolled_by_drag = True
    private(ctrl, "pressed_path_button")(fake_event(wx.MouseEvent), 0)
    assert ctrl.get_path() == folder / "sub"
    assert not ctrl.scrolled_by_drag


def test_back_through_the_last_paths(
    ctrl: pathctrl.PathCtrl, folder: Path, tmp_path: Path
) -> None:
    ctrl.set_path(folder)
    ctrl.set_path(tmp_path)
    ctrl.set_last_path()
    assert ctrl.get_path() == folder


@pytest.mark.parametrize("chosen", [True, False])
def test_path_from_the_popup_list(
    ctrl: pathctrl.PathCtrl,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    chosen: bool,
) -> None:
    def show(dlg: pathctrl.PopupPathlist) -> bool:
        dlg.path = str(folder) if chosen else None
        return chosen

    monkeypatch.setattr(pathctrl.PopupPathlist, "ShowModal", show)
    click(ctrl.button_down)
    assert ctrl.get_path() == (folder if chosen else folder / "sub")


def test_popup_list(ctrl: pathctrl.PathCtrl) -> None:
    dlg = pathctrl.PopupPathlist(ctrl, ["/srv/a", "/srv/b"])

    def choose() -> None:
        dlg.lb.SetSelection(1)
        private(dlg, "list_box")(fake_event(wx.MouseEvent))

    assert modal(dlg, choose)
    assert dlg.path == "/srv/b"


def test_popup_list_is_closed_by_escape(ctrl: pathctrl.PathCtrl) -> None:
    dlg = pathctrl.PopupPathlist(ctrl, ["/srv/a"])
    evt = fake_event(wx.KeyEvent, GetKeyCode=wx.WXK_ESCAPE)
    assert modal(dlg, lambda: private(dlg, "key_down")(evt)) == 0
    assert dlg.path is None


def test_path_menu(
    ctrl: pathctrl.PathCtrl,
    menus: Menus,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    texts = [str(folder / "missing"), str(folder)]
    monkeypatch.setattr(pathctrl.clipboard, "get_text", lambda: texts.pop(0))
    evt = fake_event(
        wx.MouseEvent,
        GetEventObject=ctrl.button_panel,
        GetPosition=wx.Point(0, 0),
    )
    popup = private(ctrl, "popup_scroll_mode")
    menus.choice = "Manual scrolling with pressed mouse button"
    popup(evt)
    assert ctrl.scrollmode == pathctrl.SCROLL_MODE_LEFTRIGHT_DOWN
    menus.choice = "Automatic scrolling"
    popup(evt)
    assert ctrl.scrollmode == pathctrl.SCROLL_MODE_MOTION
    menus.choice = "Paste address"
    popup(evt)
    assert ctrl.get_path() == folder / "sub"  # a missing path is ignored
    popup(evt)
    assert ctrl.get_path() == folder


# ============================================================================ #
# Path infos


def test_path_info_values(wx_app: wx.App, folder: Path) -> None:
    info = pathdata.PathInfo.from_path(folder / "a.txt", pathdata.DataBuffer())
    assert info.get("size")
    assert info.get("mtime")
    assert info.get("fictional", "default") == "default"
    bits = pathdata.stat.FILE_ATTRIBUTE_READONLY
    assert pathdata.get_attr_chars(bits) == "R"
    assert pathdata.get_time_str(float("inf")) == ""
