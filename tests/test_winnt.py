"""Tests for :mod:`ablib.winnt` against stub pywin32 modules."""

import importlib
import os
import struct
import sys
import types
from collections.abc import Iterator
from pathlib import PureWindowsPath as WinPath
from typing import TYPE_CHECKING

import pytest

import ablib
from ablib import ospath
from tests.conftest import FakeComError, FakeShellLink, FakeWin32Error

if TYPE_CHECKING:
    import ablib.winnt

DRIVES = ["A:\\", "C:\\", "D:\\", "E:\\", "F:\\", "G:\\", "H:\\"]
SHARES = {"Y:": "\\\\server\\share", "Z:": "\\\\Server\\Share"}


@pytest.fixture
def winnt(
    pywin32: types.SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> Iterator[types.ModuleType]:
    """Import winnt with stub pywin32 and Windows paths."""
    sys.modules.pop("ablib.winnt", None)
    mod = importlib.import_module("ablib.winnt")
    fake_os = types.SimpleNamespace(
        environ=os.environ,
        fspath=os.fspath,
        listdrives=lambda: DRIVES,
        getpid=lambda: 42,
    )
    monkeypatch.setattr(mod, "os", fake_os)
    monkeypatch.setattr(mod, "Path", WinPath)
    yield mod
    sys.modules.pop("ablib.winnt", None)
    if hasattr(ablib, "winnt"):
        delattr(ablib, "winnt")


class Window:
    def GetHandle(self) -> int:  # noqa: N802 - mirrors the win32 API
        return 7


# ============================================================================ #
# Drives and folders


def test_drive_unc_map(winnt: types.ModuleType) -> None:
    winnt.os.listdrives = lambda: [*DRIVES, "Y:\\", "Z:\\"]
    assert winnt.get_drive_unc_map() == SHARES
    # The first drive of a share point wins
    assert winnt.get_drive_unc_map(swap=True) == {"\\\\server\\share": "Y:"}


def test_unc_to_drive(winnt: types.ModuleType) -> None:
    winnt.os.listdrives = lambda: ["C:\\", "Z:\\"]
    assert winnt.unc_to_drive("C:\\x") == WinPath("C:\\x")
    assert winnt.unc_to_drive("x\\y") == WinPath("x\\y")
    assert winnt.unc_to_drive("\\\\SERVER\\share\\x") == WinPath("Z:\\x")
    assert winnt.unc_to_drive("\\\\SERVER\\share") == WinPath("Z:\\")
    other = "\\\\other\\share\\x"
    assert winnt.unc_to_drive(other) == WinPath(other)
    assert winnt.unc_to_drive(other, "C:\\") == WinPath("C:\\")


def test_get_drives(winnt: types.ModuleType) -> None:
    assert winnt.get_drives() == [
        (WinPath("A:\\"), ospath.DRIVE_FLOPPY),
        (WinPath("C:\\"), ospath.DRIVE_FIXED),
        (WinPath("D:\\"), ospath.DRIVE_REMOVABLE),
        (WinPath("E:\\"), ospath.DRIVE_REMOVABLE),
        (WinPath("F:\\"), ospath.DRIVE_REMOTE),
        (WinPath("G:\\"), ospath.DRIVE_CDROM),
        (WinPath("H:\\"), ospath.DRIVE_UNKNOWN),
    ]


def test_get_volume_name(
    winnt: types.ModuleType,
    pywin32: types.SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert winnt.get_volume_name("C:") == "Data"
    assert pywin32.calls[-1] == ("GetVolumeInformation", "C:\\")
    assert winnt.get_volume_name(WinPath("C:\\dir")) == "Data"
    assert pywin32.calls[-1] == ("GetVolumeInformation", "C:\\")
    failing = pywin32.calls.make("GetVolumeInformation", error=FakeWin32Error())
    monkeypatch.setattr(pywin32.win32api, "GetVolumeInformation", failing)
    assert winnt.get_volume_name("X:") == ""


def test_get_special_folders(
    winnt: types.ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("USERPROFILE", "APPDATA", "HOMEDRIVE", "TEMP", "PROGRAMFILES"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ALLUSERSPROFILE", "C:\\ProgramData")
    monkeypatch.setenv("TEMP", "C:\\Temp")
    monkeypatch.setenv("HOMEDRIVE", "C:")
    monkeypatch.setenv("APPDATA", "C:\\missing")
    monkeypatch.setattr(
        WinPath, "is_dir", lambda p: p.name != "missing", raising=False
    )
    assert winnt.get_special_folders() == [
        ("All users profile", WinPath("C:\\ProgramData")),
        ("All users desktop", WinPath("C:\\csidl1")),
        ("Home drive", WinPath("C:\\")),
        ("Favorites", WinPath("C:\\csidl3")),
        ("Start menu", WinPath("C:\\csidl5")),
        ("History", WinPath("C:\\csidl7")),
        ("System directory", WinPath("C:\\csidl9")),
        ("Temporary directory", WinPath("C:\\Temp")),
    ]


def test_get_link_target(
    winnt: types.ModuleType,
    pywin32: types.SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ospath, "IS_WIN32", False)
    assert winnt.get_link_target("C:\\a.lnk") == WinPath("C:\\a.lnk")
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    assert winnt.get_link_target("C:\\a.lnk") == WinPath("C:\\target")
    assert winnt.get_link_target("C:\\a.txt") == WinPath("C:\\a.txt")

    # A link without a file system target, e.g. to the control panel
    def no_target(self: FakeShellLink, *args: object) -> tuple[str, None]:
        return ("", None)

    monkeypatch.setattr(FakeShellLink, "GetPath", no_target, raising=False)
    assert winnt.get_link_target("C:\\a.lnk") is None
    failing = pywin32.calls.make("CoCreateInstance", error=FakeComError())
    monkeypatch.setattr(pywin32.pythoncom, "CoCreateInstance", failing)
    assert winnt.get_link_target("C:\\a.lnk") is None


# ============================================================================ #
# Clipboard


def test_paths_to_and_from_clipboard(
    winnt: types.ModuleType, pywin32: types.SimpleNamespace
) -> None:
    clipboard = pywin32.win32clipboard
    assert winnt.get_paths_from_clipbrd() == []
    winnt.set_paths_to_clipbrd(["C:\\a", WinPath("C:\\b")])
    data = clipboard.data[clipboard.CF_HDROP]
    assert struct.unpack("lllll", data[: struct.calcsize("lllll")])[0] == 20
    assert data.endswith("C:\\a\0C:\\b\0\0".encode("utf_16_le"))
    clipboard.data[clipboard.CF_HDROP] = ("C:\\a", "C:\\b")
    assert winnt.get_paths_from_clipbrd() == [
        WinPath("C:\\a"),
        WinPath("C:\\b"),
    ]
    assert clipboard.closed == 3


def test_clipboard_busy(
    winnt: types.ModuleType,
    pywin32: types.SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pywin32.win32clipboard.busy = 10
    assert winnt.get_paths_from_clipbrd() == []
    assert capsys.readouterr().out.count("Fail to open clipboard!") == 10
    pywin32.win32clipboard.busy = 1
    winnt.set_paths_to_clipbrd(["C:\\a"], flush=False)
    assert pywin32.win32clipboard.data


def test_dropeffect(
    winnt: types.ModuleType, pywin32: types.SimpleNamespace
) -> None:
    assert winnt.get_dropeffect_from_clipbrd() is None
    winnt.set_dropeffect_to_clipbrd(move=True)
    assert winnt.get_dropeffect_from_clipbrd() == 2
    winnt.set_dropeffect_to_clipbrd(flush=True)
    assert winnt.get_dropeffect_from_clipbrd() == 1
    pywin32.win32clipboard.data[49000] = b"\x05"
    assert winnt.get_dropeffect_from_clipbrd() == 5


# ============================================================================ #
# Shell file operations


def test_del2recycler(
    winnt: types.ModuleType,
    pywin32: types.SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert winnt.del2recycler() is None
    assert winnt.del2recycler(
        "C:\\a", WinPath("C:\\b"), allowundo=True, silent=True
    ) == (
        0,
        False,
    )
    assert pywin32.calls[-1] == (
        "SHFileOperation",
        (None, 3, "C:\\a\0C:\\b", None, 0x454, None, None),
    )
    winnt.del2recycler("C:\\a", window=Window())
    assert pywin32.calls[-1][1][:1] == (7,)
    monkeypatch.setattr(winnt, "wx", None)
    winnt.del2recycler("C:\\a")
    assert pywin32.calls[-1][1][0] is None


def test_insert2dir(
    winnt: types.ModuleType,
    pywin32: types.SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert winnt.insert2dir() is None
    monkeypatch.setattr(winnt, "wx", None)
    winnt.insert2dir("C:\\src\\a", dir="C:\\dst")
    assert pywin32.calls[-1] == (
        "SHFileOperation",
        (None, 2, "C:\\src\\a", "C:\\dst", 0, None, None),
    )
    winnt.insert2dir(
        "C:\\DST\\a", dir=WinPath("C:\\dst"), do_move=True, window=Window()
    )
    assert pywin32.calls[-1][1][:5] == (7, 1, "C:\\DST\\a", "C:\\dst", 8)


# ============================================================================ #
# Processes and links


def process(pid: int, name: str, parent: int) -> types.SimpleNamespace:
    return types.SimpleNamespace(
        ProcessId=pid, Name=name, ParentProcessId=parent
    )


@pytest.fixture
def processes(
    winnt: types.ModuleType,
    pywin32: types.SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> "ablib.winnt.Process":
    wmi = types.SimpleNamespace(
        _oleobj_="ole",
        ExecQuery=lambda query: [
            process(0, "idle", 0),
            process(1, "init", 0),
            process(2, "shell", 1),
            process(3, "app", 2),
            process(4, "app", 2),
        ],
    )
    monkeypatch.setattr(pywin32.client, "GetObject", lambda name: wmi)
    return winnt.Process()


def test_process_queries(processes: "ablib.winnt.Process") -> None:
    assert processes.get_current_pid() == 42
    assert processes.get_names() == ["idle", "init", "shell", "app"]
    assert processes.get_pids() == [0, 1, 2, 3, 4]
    assert processes.get_name2pid(2) == "shell"
    assert processes.get_name2pid(9) is None
    assert processes.get_pids2name("app") == [3, 4]
    assert processes.get_pids2name("none") == []
    assert processes.get_property_value(3, "ParentProcessId") == 2
    assert processes.get_property_value(3, "Missing") is None
    assert processes.get_property_value(9, "Name") is None
    assert processes.get_child_pids(1) == [2, 3, 4]


def test_child_pids_with_a_cycle(processes: "ablib.winnt.Process") -> None:
    processes.proc2pid = {2: process(2, "a", 3), 3: process(3, "b", 2)}
    assert processes.get_child_pids(2) == [3]


def test_process_terminate(
    processes: "ablib.winnt.Process",
    pywin32: types.SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert processes.terminate("app", 1) is None
    assert processes.terminate(2) is None
    opened = [c for c in pywin32.calls if c[0] == "OpenProcess"]
    assert [c[3] for c in opened] == [3, 4, 2]
    error = FakeWin32Error("denied")
    failing = pywin32.calls.make("OpenProcess", error=error)
    monkeypatch.setattr(pywin32.win32api, "OpenProcess", failing)
    assert processes.terminate(2) is error


def test_link(winnt: types.ModuleType) -> None:
    link = winnt.Link("C:\\a.lnk")
    assert link.filename == WinPath("C:\\a.lnk")
    link.set_arguments("-a")
    link.set_description("Fictional link")
    link.set_icon_location("C:\\icon.ico", 1)
    link.set_path("C:\\b")
    link.set_relative_path("..\\b")
    link.set_working_dir("C:\\")
    link.set_show_command(3)
    assert link.get_arguments() == ("-a",)
    assert link.get_description() == ("Fictional link",)
    assert link.get_icon_location() == ("C:\\icon.ico", 1)
    assert link.get_path() == ("C:\\b",)
    assert link.get_working_dir() == ("C:\\",)
    assert link.get_show_command() == (3,)
    link.save()
    link.save("C:\\c.lnk")
    assert link.link.values["Saved"] == "C:\\c.lnk"
    assert winnt.Link().filename is None
    with pytest.raises(ValueError, match="no filename"):
        winnt.Link().save()
