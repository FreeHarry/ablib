"""Tests for :mod:`ablib.ui.filetype` with a fake registry."""

import importlib
import os
import sys
import types
from collections.abc import Iterator
from pathlib import Path

import pytest
import wx

from tests.conftest import FakeWin32Error, module

REGISTRY = {
    ".txt": "txtfile",
    "txtfile": "Text Document",
    r"txtfile\shell\open\command": '"C:\\edit.exe" "%1"',
    r"txtfile\shell\print\command": 'C:\\edit.exe /p "%1"',
    r"txtfile\DefaultIcon": "%1",
    ".doc": "docfile",
    r".doc\DefaultIcon": '"c:\\winnt\\icons.dll",3',
    ".bat": "batfile",
    r"batfile\shell\open\command": "C:\\cmd.exe /c %1",
    ".exe": "exefile",
    r"exefile\DefaultIcon": "%1",
    ".ico": "icofile",
    r"icofile\DefaultIcon": "%1",
    ".odd": "oddfile",
    r"oddfile\DefaultIcon": "%1",
    ".emp": "empfile",
    "empfile": "",
    ".bad": "badfile",
    r"badfile\DefaultIcon": "C:\\bad.dll,1",
    ".scl": "sclfile",
    r"sclfile\DefaultIcon": "C:\\scaled.dll,1",
}
REAL_ICON = wx.Icon


def normalized(icon_path: str) -> str:
    """Return the icon path as Windows or POSIX normalises it."""
    if icon_path.startswith("%SystemRoot%\\icons"):
        return os.path.expandvars(icon_path)
    return os.path.normcase(icon_path)


def query_value(root: str, key: str) -> str:
    return REGISTRY[open_key(root, key)]


def open_key(root: str, path: str) -> str:
    if path not in REGISTRY:
        raise OSError(path)
    return path


def fake_icon(*args: object) -> wx.Icon:
    """Return a valid icon, unless the path says it is bad or scaled."""
    if not args:
        return REAL_ICON()
    path, size = str(args[0]), args[2:]
    if "bad" in path or ("scaled" in path and size[:1] in [(), (16,)]):
        return REAL_ICON()
    icon = REAL_ICON()
    icon.CopyFromBitmap(wx.ArtProvider.GetBitmap(wx.ART_NORMAL_FILE))
    return icon


EXTRACTED: dict[str, int | None] = {"result": 1}


def extract_icon(hinst: int, name: str, index: int) -> int:
    if EXTRACTED["result"] is None:
        raise FakeWin32Error(name)
    return EXTRACTED["result"]


class FakeLink:
    location: tuple[str, int] = ("", 0)
    target: tuple[str, tuple[int, ...]] | None = ("", (0,))

    def __init__(self, name: str) -> None:
        self.name = name

    def get_icon_location(self) -> tuple[str, int]:
        return self.location

    def get_path(self) -> tuple[str, tuple[int, ...]] | None:
        return self.target


@pytest.fixture
def filetype(
    monkeypatch: pytest.MonkeyPatch,
    pywin32: types.SimpleNamespace,
    wx_app: wx.App,
) -> Iterator[types.ModuleType]:
    winreg = module(
        "winreg",
        HKEY_CLASSES_ROOT="HKCR",
        QueryValue=query_value,
        OpenKey=open_key,
        EnumValue=lambda key, index: ("", REGISTRY[key], 1),
    )
    EXTRACTED["result"] = 1
    win32gui = module("win32gui", ExtractIcon=extract_icon)
    monkeypatch.setitem(sys.modules, "winreg", winreg)
    monkeypatch.setitem(sys.modules, "win32gui", win32gui)
    mod = importlib.import_module("ablib.ui.filetype")
    monkeypatch.setattr(mod, "_icon_buf", {})
    monkeypatch.setattr(mod.winnt, "Link", FakeLink)
    monkeypatch.setattr(wx, "Icon", fake_icon)
    yield mod
    # Imported against the stubs; never reuse it
    del sys.modules["ablib.ui.filetype"]


def test_names(filetype: types.ModuleType) -> None:
    assert filetype.FileTyp("txt").ext == ".txt"
    assert filetype.FileTyp("*.TXT").ext == ".txt"
    assert filetype.FileTyp("a.lnk").islink
    assert filetype.FileTyp("a.txt", islink=True).islink
    assert filetype.FileTyp("a.txt").mimetyp == "txtfile"
    assert filetype.FileTyp("a.none").mimetyp is None


def test_descriptions(filetype: types.ModuleType, tmp_path: Path) -> None:
    assert filetype.FileTyp("a.txt").get_description() == "Text Document"
    assert filetype.FileTyp("a.emp").get_description() == "File"
    assert filetype.FileTyp("a.none").get_description() == "File"
    assert filetype.FileTyp(str(tmp_path)).get_description() == "Directory"


def test_commands(filetype: types.ModuleType) -> None:
    ft = filetype.FileTyp("a.txt")
    assert ft.get_open_command() == '"C:\\edit.exe" "%1"'
    assert ft.get_print_command() == 'C:\\edit.exe /p "%1"'
    ft = filetype.FileTyp("a.none")
    assert ft.get_open_command() is None
    assert ft.get_print_command() is None
    assert ft.get_icon_command() is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("a.txt", "C:\\edit.exe;0"),
        ("a.doc", "%SystemRoot%\\icons.dll;3"),
        ("a.bat", "C:\\cmd.exe;0"),
        ("a.exe", "a.exe;0"),
        ("a.ico", "a.ico"),
        ("a.odd", None),
        ("a.none", None),
    ],
)
def test_icon_path(
    filetype: types.ModuleType, name: str, expected: str | None
) -> None:
    icon_path = filetype.FileTyp(name).get_icon_path(True)
    assert icon_path == (expected and normalized(expected))


@pytest.mark.parametrize("result", [0, None])
def test_icon_path_of_exe_without_icon(
    filetype: types.ModuleType, result: int | None
) -> None:
    EXTRACTED["result"] = result
    icon_path = filetype.FileTyp("a.exe").get_icon_path()
    assert icon_path == normalized(filetype.DEFAULT_ICON_EXE)


def test_icon_path_of_ico_without_iconfile(filetype: types.ModuleType) -> None:
    assert filetype.FileTyp("a.ico").get_icon_path() is None


@pytest.mark.parametrize(
    ("location", "target", "expected"),
    [
        (("C:\\a.dll", 4), None, "C:\\a.dll;4"),
        (("C:\\a.ico", 0), None, "C:\\a.ico"),
        (("", 0), ("C:\\dir", (16,)), "folder"),
        (("", 0), ("C:\\f.txt", (0,)), normalized("C:\\edit.exe;0")),
    ],
)
def test_link_icon_command(
    filetype: types.ModuleType,
    location: tuple[str, int],
    target: tuple[str, tuple[int, ...]] | None,
    expected: str,
) -> None:
    FakeLink.location, FakeLink.target = location, target
    if expected == "folder":
        expected = filetype.DEFAULT_ICON_FOLDER
    assert filetype.FileTyp("a.lnk").get_icon_command() == expected


@pytest.mark.parametrize("buffered", [False, True])
@pytest.mark.parametrize("name", ["a.txt", "a.exe", "a.scl", "a.bad", "a.none"])
def test_icons(filetype: types.ModuleType, name: str, buffered: bool) -> None:
    ft = filetype.FileTyp(name, buffered=buffered)
    assert ft.get_icon_from_extension((16, 16)).IsOk()
    assert ft.size == (16, 16)
    assert ft.get_bitmap_from_extension((16, 16)).IsOk()


def test_buffered_icons_depend_on_size(filetype: types.ModuleType) -> None:
    ft = filetype.FileTyp("a.txt", buffered=True)
    small = ft.get_icon_from_extension((16, 16))
    assert ft.get_icon_from_extension((16, 16)) is small
    assert ft.get_icon_from_extension((32, 32)) is not small


def test_icons_of_dirs_and_links(
    filetype: types.ModuleType, tmp_path: Path
) -> None:
    assert filetype.FileTyp(str(tmp_path)).get_icon_from_extension().IsOk()
    icon = filetype.FileTyp("a.txt", islink=True).get_icon_from_extension(
        (16, 16)
    )
    assert icon.IsOk()


def test_missing_icon_file(filetype: types.ModuleType, tmp_path: Path) -> None:
    REGISTRY[r".gone\DefaultIcon"] = str(tmp_path / "gone.dll")
    try:
        icon = filetype.FileTyp("a.gone").get_icon_from_extension((16, 16))
    finally:
        del REGISTRY[r".gone\DefaultIcon"]
    assert icon.IsOk()


def test_default_icons_fall_back_to_any_size(
    filetype: types.ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    sizes = []

    def shell_icon(
        index: int | str, size: tuple[int, int] = (-1, -1)
    ) -> wx.Icon:
        sizes.append(size)
        return fake_icon("bad" if size != (-1, -1) else "ok")

    monkeypatch.setattr(filetype, "get_shell_icon", shell_icon)
    ft = filetype.FileTyp("a.none", islink=True)
    assert ft.get_icon_from_extension((16, 16)).IsOk()
    assert sizes == [(16, 16), (-1, -1), (16, 16), (-1, -1)]


def test_shell_icons(filetype: types.ModuleType) -> None:
    icon = filetype.get_shell_icon(3, (16, 16))
    assert icon.IsOk()
    assert filetype.get_shell_icon(3, (16, 16)) is icon
    assert filetype.get_shell_icon("C:\\scaled.dll;1", (16, 16)).IsOk()
    assert not filetype.get_shell_icon("C:\\bad.dll;1", (16, 16)).IsOk()
    assert filetype.get_shell_bmp(3, (16, 16)).IsOk()
    assert filetype.get_folder_icon((16, 16)).IsOk()
    assert filetype.get_folder_bmp((16, 16)).IsOk()
    assert filetype.get_folder_bmp().IsOk()
