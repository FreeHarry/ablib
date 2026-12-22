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
    assert "%" in dlg.text4.GetLabel()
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
    def rename(self: Path, target: Path) -> Never:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(Path, "rename", rename)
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
    with pytest.raises(IsADirectoryError, match="folder"):
        delete(str(folder))


def test_close(frame: wx.Frame) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy")
    dlg.Close()
    assert pump(lambda: gone(dlg))
    dlg.close_dialog()
