"""Tests for :mod:`ablib.ui.copydialog`."""

import errno
from pathlib import Path
from typing import Any, Never

import pytest
import wx

from ablib.etc import ProcessBreakError
from ablib.ui import copydialog
from tests.ui.conftest import click, gone, private, pump


@pytest.fixture
def answers(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Answer the message and replace dialogs; record their messages."""
    replies: dict[str, Any] = {"message": wx.ID_OK, "replace": []}
    asked = []

    def message(dlg: wx.MessageDialog) -> int:
        asked.append(dlg.GetMessage())
        return replies["message"]

    def replace(dlg: copydialog.repldialog.ReplDialog) -> int:
        asked.append("replace?")
        return replies["replace"].pop(0)

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", message)
    monkeypatch.setattr(copydialog.repldialog.ReplDialog, "ShowModal", replace)
    replies["asked"] = asked
    return replies


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    (src / "folder" / "sub").mkdir(parents=True)
    (src / "folder" / "sub" / "deep.txt").write_text("deep", encoding="utf-8")
    (src / "folder" / "a.txt").write_text("a" * 100, encoding="utf-8")
    (src / "file.txt").write_text("file", encoding="utf-8")
    (tmp_path / "dst").mkdir()
    return tmp_path


def names(path: Path) -> list[Path]:
    return sorted(
        (root / name).relative_to(path)
        for root, dirs, files in path.walk()
        for name in dirs + files
    )


def test_copy_tree(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy", "Copying files")
    src, dst = tree / "src", tree / "dst"
    result = dlg.copy([str(src / "folder"), src / "file.txt"], str(dst))
    assert result == [dst / "folder", dst / "file.txt"]
    assert names(dst) == [
        Path("file.txt"),
        Path("folder"),
        Path("folder", "a.txt"),
        Path("folder", "sub"),
        Path("folder", "sub", "deep.txt"),
    ]
    assert names(src) == names(dst)
    assert dlg.text2.GetLabel() == "file.txt"
    assert dlg.text4.GetLabel() == "0.01 MB from 0.01 MB (100%)"
    assert not dlg.cancel_btn.IsEnabled()


def test_copy_into_same_folder_renames(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    src = tree / "src"
    (src / "file (2).txt").write_text("taken", encoding="utf-8")
    result = dlg.copy([str(src / "folder"), str(src / "file.txt")], src)
    assert result == [src / "folder (2)", src / "file (3).txt"]
    assert (src / "folder (2)" / "sub" / "deep.txt").is_file()
    assert (src / "file (3).txt").read_text(encoding="utf-8") == "file"


def test_move_into_same_folder_fails(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    dlg = copydialog.CopyDialog(frame, "Move")
    src = tree / "src"
    assert dlg.move([str(src / "file.txt")], str(src)) == []
    assert answers["asked"] == ["Source and destination are identical!"]


def test_move_tree(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    dlg = copydialog.CopyDialog(frame, "Move")
    src, dst = tree / "src", tree / "dst"
    dlg.move([str(src / "folder"), str(src / "file.txt")], str(dst))
    assert names(src) == []
    assert (dst / "folder" / "sub" / "deep.txt").is_file()


def test_move_to_other_file_system(
    frame: wx.Frame,
    tree: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def replace(self: Path, target: Path) -> Never:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(Path, "replace", replace)
    dlg = copydialog.CopyDialog(frame, "Move")
    src, dst = tree / "src", tree / "dst"
    dlg.move([str(src / "file.txt")], str(dst))
    assert not (src / "file.txt").exists()
    assert (dst / "file.txt").read_text(encoding="utf-8") == "file"
    assert answers["asked"] == []


@pytest.mark.parametrize(
    ("replies", "content"),
    [
        ([wx.ID_YES], "file"),
        ([wx.ID_NO], "old"),
        ([wx.ID_CANCEL], "old"),
        ([wx.ID_YESTOALL], "file"),
        ([wx.ID_NOTOALL], "old"),
    ],
)
def test_existing_files(
    frame: wx.Frame,
    tree: Path,
    answers: dict[str, Any],
    replies: list[int],
    content: str,
) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    src, dst = tree / "src", tree / "dst"
    (src / "two.txt").write_text("two", encoding="utf-8")
    for name in ("file.txt", "two.txt"):
        (dst / name).write_text("old", encoding="utf-8")
        (dst / name).chmod(0o444)
    answers["replace"] = [*replies, wx.ID_YES]
    dlg.copy([str(src / "file.txt"), str(src / "two.txt")], str(dst))
    assert (dst / "file.txt").read_text(encoding="utf-8") == content
    asked = answers["asked"].count("replace?")
    assert asked == (2 if replies[0] in (wx.ID_YES, wx.ID_NO) else 1)


def test_no_to_all_copies_missing_files(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    src, dst = tree / "src", tree / "dst"
    (dst / "file.txt").write_text("old", encoding="utf-8")
    answers["replace"] = [wx.ID_NOTOALL]
    dlg.copy([src / "file.txt", src / "folder"], dst)
    assert (dst / "file.txt").read_text(encoding="utf-8") == "old"
    assert (dst / "folder" / "a.txt").exists()


def test_every_dialog_shows_the_folders(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    src, dst = tree / "src", tree / "dst"
    for _i in range(2):
        dlg = copydialog.CopyDialog(frame, "Copy")
        answers["replace"] = [wx.ID_YES]
        dlg.copy([src / "file.txt"], dst)
        assert dlg.text3.GetLabel() == 'From "src" to "dst"'


def test_failed_move_removes_partial_copy(
    frame: wx.Frame,
    tree: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing(*args: object) -> Never:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", failing)
    monkeypatch.setattr(copydialog.shutil, "copystat", failing)
    src, dst = tree / "src", tree / "dst"
    copydialog.CopyDialog(frame, "Move").move([src / "file.txt"], dst)
    assert (src / "file.txt").exists()
    assert not (dst / "file.txt").exists()


@pytest.mark.parametrize("move", [False, True])
def test_linked_folder_keeps_source(
    frame: wx.Frame, tree: Path, answers: dict[str, Any], move: bool
) -> None:
    src, dst = tree / "src", tree / "dst"
    try:
        (dst / "folder").symlink_to(src / "folder", target_is_directory=True)
    except OSError:
        pytest.skip("no symlinks here")
    answers["replace"] = [wx.ID_YESTOALL]
    copydialog.CopyDialog(frame, "Copy").copy([src / "folder"], dst, move)
    assert (src / "folder" / "a.txt").read_text(encoding="utf-8") == "a" * 100
    assert "Source and destination are identical!" in answers["asked"]


def test_replaced_link_keeps_target(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    src, dst, target = tree / "src", tree / "dst", tree / "target.txt"
    target.write_text("target", encoding="utf-8")
    try:
        (dst / "file.txt").symlink_to(target)
    except OSError:
        pytest.skip("no symlinks here")
    mode = target.stat().st_mode
    answers["replace"] = [wx.ID_YES]
    copydialog.CopyDialog(frame, "Copy").copy([src / "file.txt"], dst)
    assert (dst / "file.txt").read_text(encoding="utf-8") == "file"
    assert not (dst / "file.txt").is_symlink()
    assert target.read_text(encoding="utf-8") == "target"
    assert target.stat().st_mode == mode


def test_copy_error(
    frame: wx.Frame,
    tree: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    src, dst = tree / "src", tree / "dst"

    def failing(src: object, dst: object) -> Never:
        raise OSError("disk full")

    monkeypatch.setattr(copydialog.shutil, "copystat", failing)
    dlg.copy([str(src / "file.txt")], str(dst))
    assert answers["asked"] == ["disk full"]
    assert not (dst / "file.txt").exists()


def test_unexpected_error(
    frame: wx.Frame,
    tree: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    src, dst = tree / "src", tree / "dst"

    def failing(path: Path, **kwargs: object) -> Never:
        raise OSError("no access")

    monkeypatch.setattr(copydialog.Path, "mkdir", failing)
    dlg.copy([str(src / "folder")], str(dst))
    assert answers["asked"] == ["no access"]


def test_break_by_user(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    src, dst = tree / "src", tree / "dst"
    (src / "big.bin").write_bytes(b"x" * 300_000)
    answers["message"] = wx.ID_NO
    dlg.copy_process_isrun = True
    click(dlg.cancel_btn)
    assert dlg.stop
    dlg.copy([str(src / "big.bin")], str(dst))
    assert (dst / "big.bin").stat().st_size == 300_000

    answers["message"] = wx.ID_YES
    set_progress = private(dlg, "set_progress")
    set_progress(maxval=10)
    dlg.stop = True
    with pytest.raises(ProcessBreakError):
        set_progress(1)


def test_break_removes_partial_copy(
    frame: wx.Frame,
    tree: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    src, dst = tree / "src", tree / "dst"
    (src / "big.bin").write_bytes(b"x" * 300_000)
    answers["message"] = wx.ID_YES

    def user_stops(value: int, **kwargs: object) -> None:
        dlg.stop = dlg.copy_process_isrun

    monkeypatch.setattr(dlg.progressbar, "set", user_stops)
    dlg.copy([str(src / "big.bin"), str(src / "file.txt")], str(dst))
    assert answers["asked"] == ["Really break process?"]
    assert names(dst) == []
    assert (src / "big.bin").exists()


def test_delete_old_file_errors(frame: wx.Frame, tmp_path: Path) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    delete = private(dlg, "del_old_file")
    assert delete(str(tmp_path / "missing"))
    assert delete(str(tmp_path / "missing"), True)
    folder = tmp_path / "folder"
    folder.mkdir()
    assert delete(str(folder), True) is None
    # Windows denies the access
    with pytest.raises((IsADirectoryError, PermissionError), match="folder"):
        delete(str(folder))


def test_close(frame: wx.Frame) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    dlg.Close()
    assert pump(lambda: gone(dlg))
    dlg.close_dialog()


def test_copy_info_shows_ampersands(
    frame: wx.Frame, tmp_path: Path, answers: dict[str, Any]
) -> None:
    src = tmp_path / "R&D" / "a&b.txt"
    src.parent.mkdir()
    src.write_text("x", encoding="utf-8")
    dst = tmp_path / "dst"
    dst.mkdir()
    dlg = copydialog.CopyDialog(frame, "Copy")
    dlg.copy([src], dst)
    assert dlg.text2.GetLabelText() == "a&b.txt"
    assert '"R&D"' in dlg.text3.GetLabelText()


@pytest.mark.parametrize("move", [False, True])
def test_unreadable_source_keeps_the_old_file(
    frame: wx.Frame,
    tree: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    move: bool,
) -> None:
    src, dst = tree / "src" / "file.txt", tree / "dst"
    (dst / "file.txt").write_text("old", encoding="utf-8")
    path_open = Path.open

    def denied(path: Path, mode: str = "r") -> object:
        if path == src:
            raise PermissionError("denied")
        return path_open(path, mode)

    def replace(self: Path, target: Path) -> Never:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(Path, "open", denied)
    monkeypatch.setattr(Path, "replace", replace)
    answers["replace"] = [wx.ID_YES]
    dlg = copydialog.CopyDialog(frame, "Copy")
    dlg.copy([src], dst, move)
    monkeypatch.undo()
    assert answers["asked"] == ["replace?", "denied"]
    assert (dst / "file.txt").read_text(encoding="utf-8") == "old"


def test_replace_question_shows_ampersands(
    frame: wx.Frame, tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = []

    def replace(dlg: copydialog.repldialog.ReplDialog) -> int:
        shown.append(dlg.st1.GetLabelText())
        return wx.ID_NO

    monkeypatch.setattr(copydialog.repldialog.ReplDialog, "ShowModal", replace)
    src, dst = tree / "src" / "a & b.txt", tree / "dst"
    for path in (src, dst / src.name):
        path.write_text("text", encoding="utf-8")
    copydialog.CopyDialog(frame, "Copy").copy([src], dst)
    assert shown[0].count("a & b.txt") == 2


@pytest.fixture
def linked_tree(tree: Path) -> Path:
    """Add a link to a folder and a broken one to the source folder."""
    try:
        (tree / "src" / "folder" / "link").symlink_to("sub", True)
    except OSError:
        pytest.skip("no symlinks here")
    (tree / "src" / "folder" / "broken").symlink_to("missing")
    return tree


@pytest.mark.parametrize("move", [False, True])
@pytest.mark.parametrize("rename", [False, True])
def test_folder_links_stay_links(
    frame: wx.Frame,
    linked_tree: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    move: bool,
    rename: bool,
) -> None:
    src, dst = linked_tree / "src" / "folder", linked_tree / "dst"
    path_replace = Path.replace

    def replace(self: Path, target: Path) -> Path:
        if not rename and self.is_relative_to(src):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return path_replace(self, target)

    monkeypatch.setattr(Path, "replace", replace)
    copydialog.CopyDialog(frame, "Copy").copy([src], dst, move)
    assert (dst / "folder" / "link").readlink() == Path("sub")
    assert (dst / "folder" / "broken").readlink() == Path("missing")
    assert (dst / "folder" / "link" / "deep.txt").is_file()
    assert src.exists() is not move
    assert answers["asked"] == []


def test_chosen_folder_link_is_moved_itself(
    frame: wx.Frame, linked_tree: Path, answers: dict[str, Any]
) -> None:
    folder, dst = linked_tree / "src" / "folder", linked_tree / "dst"
    copydialog.CopyDialog(frame, "Move").move([folder / "link"], dst)
    assert (dst / "link").is_symlink()
    assert not (folder / "link").is_symlink()
    assert (folder / "sub" / "deep.txt").is_file()


def test_folder_links_are_copied_beside_themselves(
    frame: wx.Frame, linked_tree: Path, answers: dict[str, Any]
) -> None:
    src = linked_tree / "src"
    new = copydialog.CopyDialog(frame, "Copy").copy([src / "folder"], src)
    assert (new[0] / "link").readlink() == Path("sub")
    assert (new[0] / "broken").readlink() == Path("missing")
    assert answers["asked"] == []


def test_folder_link_replaces_after_asking(
    frame: wx.Frame, linked_tree: Path, answers: dict[str, Any]
) -> None:
    link, dst = linked_tree / "src" / "folder" / "link", linked_tree / "dst"
    (dst / "link").write_text("old", encoding="utf-8")
    answers["replace"] = [wx.ID_NO, wx.ID_YES]
    copydialog.CopyDialog(frame, "Copy").copy([link], dst)
    assert (dst / "link").is_file()
    copydialog.CopyDialog(frame, "Copy").copy([link], dst)
    assert (dst / "link").is_symlink()


def test_failed_link_keeps_the_old_file(
    frame: wx.Frame,
    linked_tree: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    link, dst = linked_tree / "src" / "folder" / "link", linked_tree / "dst"
    (dst / "link").write_text("old", encoding="utf-8")
    answers["replace"] = [wx.ID_YES]
    path_rename = Path.rename

    def rename(self: Path, target: Path) -> Path:
        if self.is_symlink():
            raise OSError("rename failed")
        return path_rename(self, target)

    dlg = copydialog.CopyDialog(frame, "Copy")
    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", rename)
        dlg.copy([link], dst)
    assert answers["asked"] == ["replace?", "rename failed"]
    assert (dst / "link").read_text(encoding="utf-8") == "old"
    assert names(dst) == [Path("link")]


def test_folder_link_never_replaces_a_folder(
    frame: wx.Frame, linked_tree: Path, answers: dict[str, Any]
) -> None:
    link, dst = linked_tree / "src" / "folder" / "link", linked_tree / "dst"
    (dst / "link").mkdir()
    answers["replace"] = [wx.ID_YES]
    copydialog.CopyDialog(frame, "Copy").copy([link], dst)
    assert not (dst / "link").is_symlink()
    assert "exists" in answers["asked"][-1]


def test_same_folder_link_is_kept(
    frame: wx.Frame, linked_tree: Path, answers: dict[str, Any]
) -> None:
    src, dst = linked_tree / "src" / "folder", linked_tree / "dst"
    for name in ("a.txt", "broken"):
        (src / name).unlink()
    (dst / "folder").symlink_to(src, target_is_directory=True)
    answers["replace"] = [wx.ID_YESTOALL]
    copydialog.CopyDialog(frame, "Move").move([src], dst)
    assert (src / "link").readlink() == Path("sub")


@pytest.fixture
def old_file(tree: Path) -> Path:
    """Add a read-only file that the copy replaces."""
    path = tree / "dst" / "file.txt"
    path.write_text("old", encoding="utf-8")
    path.chmod(0o444)
    return path


@pytest.mark.parametrize("move", [False, True])
def test_failed_copy_keeps_the_old_file(
    frame: wx.Frame,
    old_file: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    move: bool,
) -> None:
    src = old_file.parents[1] / "src" / "file.txt"
    path_open = Path.open

    def disk_full(path: Path, mode: str = "r") -> object:
        if "w" in mode:
            raise OSError("disk full")
        return path_open(path, mode)

    def replace(self: Path, target: Path) -> Never:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    answers["replace"] = [wx.ID_YES]
    dlg = copydialog.CopyDialog(frame, "Copy")
    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", disk_full)
        patch.setattr(Path, "replace", replace)
        dlg.copy([src], old_file.parent, move)
    assert answers["asked"] == ["replace?", "disk full"]
    assert old_file.read_text(encoding="utf-8") == "old"
    assert names(old_file.parent) == [Path("file.txt")]
    assert src.exists()


def test_break_keeps_the_old_file(
    frame: wx.Frame,
    old_file: Path,
    answers: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src = old_file.parents[1] / "src" / "file.txt"
    answers.update(message=wx.ID_YES, replace=[wx.ID_YES])
    dlg = copydialog.CopyDialog(frame, "Copy")
    src.write_bytes(b"x" * 300_000)

    def user_stops(value: int, **kwargs: object) -> None:
        dlg.stop = dlg.copy_process_isrun

    monkeypatch.setattr(dlg.progressbar, "set", user_stops)
    dlg.copy([src], old_file.parent)
    assert answers["asked"] == ["replace?", "Really break process?"]
    assert old_file.read_text(encoding="utf-8") == "old"
    assert names(old_file.parent) == [Path("file.txt")]


def test_long_file_name_is_replaced(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    src, dst = tree / "src" / ("x" * 251 + ".txt"), tree / "dst"
    try:
        src.write_text("new", encoding="utf-8")
    except OSError:
        pytest.skip("no long names here")
    (dst / src.name).write_text("old", encoding="utf-8")
    answers["replace"] = [wx.ID_YES]
    copydialog.CopyDialog(frame, "Copy").copy([src], dst)
    assert answers["asked"] == ["replace?"]
    assert (dst / src.name).read_text(encoding="utf-8") == "new"
    assert names(dst) == [Path(src.name)]


def test_long_link_name_is_replaced(
    frame: wx.Frame, tree: Path, answers: dict[str, Any]
) -> None:
    link, dst = tree / "src" / ("x" * 255), tree / "dst"
    try:
        link.symlink_to("folder", target_is_directory=True)
    except OSError:
        pytest.skip("no symlinks or long names here")
    (dst / link.name).write_text("old", encoding="utf-8")
    answers["replace"] = [wx.ID_YES]
    copydialog.CopyDialog(frame, "Copy").copy([link], dst)
    assert answers["asked"] == ["replace?"]
    assert (dst / link.name).readlink() == Path("folder")
    assert names(dst) == [Path(link.name)]
