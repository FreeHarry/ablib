"""Shared fixtures: test resources, a hidden wx application, stub pywin32."""

import sys
import types
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    import wx

RESOURCES_DIR = Path(__file__).parent / "resources"


def zip_package(archive: Path, package: Path, *excluded: str) -> None:
    """Zip the package without the files and folders named in ``excluded``."""
    names = {"__pycache__", *excluded}
    # Files of an unpacked sdist can be older than zip allows
    with zipfile.ZipFile(archive, "w", strict_timestamps=False) as fzip:
        for path in sorted(package.rglob("*")):
            if names.isdisjoint(path.relative_to(package).parts):
                fzip.write(path, path.relative_to(package.parent))


@pytest.fixture(scope="session")
def wx_app() -> "wx.App":
    """Return the one wx application of the test session."""
    wx = pytest.importorskip("wx")
    # Only this fixture creates the app, so any existing one is a wx.App
    return cast("wx.App", wx.GetApp() or wx.App(False))


@pytest.fixture
def frame(wx_app: "wx.App") -> Iterator["wx.Frame"]:
    """Return a hidden top window; all top windows are destroyed after."""
    wx = pytest.importorskip("wx")
    win = wx.Frame(None, title="Fictional test frame")
    wx_app.SetTopWindow(win)
    yield win
    for tlw in wx.GetTopLevelWindows():
        if isinstance(tlw, wx.Dialog) and tlw.IsModal():
            tlw.EndModal(wx.ID_CANCEL)
        tlw.Destroy()
    wx.Yield()


# ============================================================================ #
# Stub pywin32: records the calls, so Windows code runs on any platform


class Calls(list[tuple[object, ...]]):
    """Record a call and return a fixed result or raise an error."""

    def make(
        self,
        name: str,
        result: object = None,
        error: Exception | None = None,
    ) -> Callable[..., object]:
        def call(*args: object) -> object:
            self.append((name, *args))
            if error is not None:
                raise error
            return result

        return call


class FakeWin32Error(Exception):
    """Stand in for :code:`pywintypes.error`."""


class FakeComError(Exception):
    """Stand in for :code:`pywintypes.com_error`."""


class FakeShellLink:
    """A shell link object that keeps the values set."""

    def __init__(self) -> None:
        self.values: dict[str, object] = {"Path": ("C:\\target", None)}

    def __getattr__(self, name: str) -> Callable[..., object]:
        kind, key = name[:3], name[3:]
        if kind == "Get":
            return lambda *args: self.values.get(key)
        if kind == "Set":
            return lambda *args: self.values.__setitem__(key, args)
        raise AttributeError(name)

    def QueryInterface(self, iid: str) -> "FakeShellLink":  # noqa: N802 - mirrors the win32 API
        return self

    def Load(self, filename: str) -> None:  # noqa: N802 - mirrors the win32 API
        self.values["Loaded"] = filename

    def Save(self, filename: str, remember: bool) -> None:  # noqa: N802 - mirrors the win32 API
        self.values["Saved"] = filename


class FakeClipboard(types.ModuleType):
    """The clipboard as dict of format and data."""

    CF_HDROP = 15

    def __init__(self) -> None:
        super().__init__("win32clipboard")
        self.data: dict[int, object] = {}
        self.busy = 0
        self.closed = 0

    def RegisterClipboardFormat(self, name: str) -> int:  # noqa: N802 - mirrors the win32 API
        return 49000

    def OpenClipboard(self) -> None:  # noqa: N802 - mirrors the win32 API
        if self.busy:
            self.busy -= 1
            raise FakeWin32Error("busy")

    def EmptyClipboard(self) -> None:  # noqa: N802 - mirrors the win32 API
        self.data.clear()

    def CloseClipboard(self) -> None:  # noqa: N802 - mirrors the win32 API
        self.closed += 1

    def IsClipboardFormatAvailable(self, fmt: int) -> bool:  # noqa: N802 - mirrors the win32 API
        return fmt in self.data

    def GetClipboardData(self, fmt: int) -> object:  # noqa: N802 - mirrors the win32 API
        return self.data[fmt]

    def SetClipboardData(self, fmt: int, data: object) -> None:  # noqa: N802 - mirrors the win32 API
        self.data[fmt] = data


# Fictional drives: letter and win32file drive type
DRIVE_TYPES = {"A": 2, "C": 3, "D": 2, "E": 6, "F": 4, "G": 5, "H": 0}


def special_folder(hwnd: int, csidl: int, create: bool) -> str:
    """Return a path for odd CSIDL numbers; the even ones are missing."""
    if csidl % 2:
        return f"C:\\csidl{csidl}"
    raise FakeComError("no folder")


def net_connection(letter: str) -> str:
    """Return the share point of the drive; other drives are local."""
    shares = {"Y:": "\\\\server\\share", "Z:": "\\\\Server\\Share"}
    if letter not in shares:
        raise FakeWin32Error("not connected")
    return shares[letter]


def module(name: str, **attrs: object) -> types.ModuleType:
    mod = types.ModuleType(name)
    mod.__dict__.update(attrs)
    return mod


@pytest.fixture
def pywin32(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """Install stub pywin32 modules; return them and the recorded calls."""
    calls = Calls()
    shellcon = module(
        "win32com.shell.shellcon",
        CFSTR_PREFERREDDROPEFFECT="Preferred DropEffect",
        DROPEFFECT_COPY=1,
        DROPEFFECT_MOVE=2,
        FO_MOVE=1,
        FO_COPY=2,
        FO_DELETE=3,
        FOF_SILENT=0x4,
        FOF_RENAMEONCOLLISION=0x8,
        FOF_NOCONFIRMATION=0x10,
        FOF_ALLOWUNDO=0x40,
        FOF_NOERRORUI=0x400,
    )
    for number, name in enumerate(
        [
            "DESKTOP",
            "COMMON_DESKTOPDIRECTORY",
            "PERSONAL",
            "FAVORITES",
            "NETHOOD",
            "STARTMENU",
            "RECENT",
            "HISTORY",
            "STARTUP",
            "SYSTEM",
        ]
    ):
        setattr(shellcon, f"CSIDL_{name}", number)
    shell = module(
        "win32com.shell.shell",
        CLSID_ShellLink="clsid",
        IID_IShellLink="iid",
        SLGP_UNCPRIORITY=2,
        SHFileOperation=calls.make("SHFileOperation", (0, False)),
        SHGetSpecialFolderPath=special_folder,
    )
    mods = types.SimpleNamespace(
        pythoncom=module(
            "pythoncom",
            CLSCTX_INPROC_SERVER=1,
            IID_IPersistFile="persist",
            CoCreateInstance=lambda *args: FakeShellLink(),
        ),
        pywintypes=module(
            "pywintypes", error=FakeWin32Error, com_error=FakeComError
        ),
        win32api=module(
            "win32api",
            GetVolumeInformation=calls.make("GetVolumeInformation", ("Data",)),
            OpenProcess=calls.make("OpenProcess", "handle"),
            TerminateProcess=calls.make("TerminateProcess"),
            CloseHandle=calls.make("CloseHandle"),
        ),
        win32clipboard=FakeClipboard(),
        win32file=module(
            "win32file",
            DRIVE_UNKNOWN=0,
            DRIVE_REMOVABLE=2,
            DRIVE_FIXED=3,
            DRIVE_REMOTE=4,
            DRIVE_CDROM=5,
            DRIVE_RAMDISK=6,
            GetDriveType=lambda drive: DRIVE_TYPES[drive[0]],
        ),
        win32wnet=module(
            "win32wnet",
            WNetGetConnection=net_connection,
        ),
        shell=shell,
        shellcon=shellcon,
        calls=calls,
    )
    client = module(
        "win32com.client",
        GetObject=calls.make("GetObject"),
        Dispatch=calls.make("Dispatch"),
    )
    shellpkg = module("win32com.shell", shell=shell, shellcon=shellcon)
    win32com = module("win32com", client=client, shell=shellpkg)
    for name, mod in {
        "pythoncom": mods.pythoncom,
        "pywintypes": mods.pywintypes,
        "win32api": mods.win32api,
        "win32clipboard": mods.win32clipboard,
        "win32file": mods.win32file,
        "win32wnet": mods.win32wnet,
        "win32com": win32com,
        "win32com.client": client,
        "win32com.shell": shellpkg,
    }.items():
        monkeypatch.setitem(sys.modules, name, mod)
    mods.client = client
    return mods
