"""Tests for ablib.ui.clipboard; a fake keeps the real clipboard untouched."""

import runpy
import sys
import types
from pathlib import Path

import pytest
import wx

import ablib
from ablib import ospath
from ablib.ui import clipboard


class FakeClipboard:
    """A clipboard that other programs block for some calls."""

    def __init__(self) -> None:
        self.blocked = 0
        self.opened = False
        self.flushed = 0
        self.content: wx.DataObject | None = None

    def Open(self) -> bool:  # noqa: N802 - mirrors the wx API
        self.opened = not self.blocked
        self.blocked = max(0, self.blocked - 1)
        return self.opened

    def Close(self) -> None:  # noqa: N802 - mirrors the wx API
        self.opened = False

    def IsOpened(self) -> bool:  # noqa: N802 - mirrors the wx API
        return self.opened

    def Flush(self) -> bool:  # noqa: N802 - mirrors the wx API
        self.flushed += 1
        return True

    def SetData(self, data: wx.DataObject) -> bool:  # noqa: N802 - see above
        self.content = data
        return True

    def GetData(self, data: wx.DataObject) -> bool:  # noqa: N802 - see above
        if isinstance(data, wx.TextDataObject) and isinstance(
            self.content, wx.TextDataObject
        ):
            data.SetText(self.content.GetText())
            return True
        if isinstance(data, wx.FileDataObject) and isinstance(
            self.content, wx.FileDataObject
        ):
            for name in self.content.GetFilenames():
                data.AddFile(name)
            return True
        return False


@pytest.fixture
def fake(wx_app: wx.App, monkeypatch: pytest.MonkeyPatch) -> FakeClipboard:
    fake = FakeClipboard()
    monkeypatch.setattr(wx, "TheClipboard", fake)
    monkeypatch.setattr(clipboard, "DELAY", 0)
    return fake


def test_text(fake: FakeClipboard) -> None:
    assert clipboard.get_text() == ""
    assert clipboard.set_text("abc")
    assert clipboard.get_text() == "abc"
    assert not fake.opened


def test_retries_while_blocked(fake: FakeClipboard) -> None:
    fake.blocked = clipboard.RETRIES - 1
    assert clipboard.set_text("abc")
    fake.blocked = clipboard.RETRIES - 1
    assert clipboard.get_text() == "abc"


def test_gives_up_if_blocked(fake: FakeClipboard) -> None:
    fake.blocked = 2 * clipboard.RETRIES
    assert not clipboard.set_text("abc")
    assert clipboard.get_text() == ""
    assert fake.content is None


@pytest.mark.parametrize(
    ("platform", "flushed"), [("__WXMSW__", 1), ("__WXGTK__", 0)]
)
def test_flush(
    fake: FakeClipboard,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    flushed: int,
) -> None:
    monkeypatch.setattr(wx, "Platform", platform)
    assert clipboard.set_text("abc", flush=False)
    assert fake.flushed == 0
    fake.opened = True
    assert clipboard.flush_data()
    assert fake.flushed == flushed


def test_paths(
    fake: FakeClipboard, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(ospath, "IS_WIN32", False)
    paths = [tmp_path / "a.txt", tmp_path / "b.txt"]
    assert clipboard.get_paths() == []
    clipboard.set_paths(paths, cut=True)
    assert clipboard.get_paths() == paths
    assert clipboard.is_cut(paths)
    assert not clipboard.is_cut(paths[:1])
    clipboard.reset_cut()
    assert not clipboard.is_cut(paths)
    clipboard.set_paths(paths)
    assert not clipboard.is_cut(paths)


def test_import_without_winnt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    monkeypatch.delattr(ablib, "winnt", raising=False)
    monkeypatch.setitem(sys.modules, "ablib.winnt", None)
    names = runpy.run_module("ablib.ui.clipboard")
    with pytest.raises(ImportError):
        names["get_paths"]()


def test_paths_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    paths = [Path("a.txt"), Path("b.txt")]
    state: dict[str, object] = {}
    winnt = types.SimpleNamespace(
        get_paths_from_clipbrd=lambda: state["paths"],
        set_paths_to_clipbrd=lambda p: state.update(paths=p),
        get_dropeffect_from_clipbrd=lambda: state["effect"],
        set_dropeffect_to_clipbrd=lambda move: state.update(
            effect=2 if move else 5
        ),
    )
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    monkeypatch.setitem(sys.modules, "ablib.winnt", winnt)
    monkeypatch.setattr(ablib, "winnt", winnt, raising=False)
    clipboard.set_paths(paths, cut=True)
    assert clipboard.get_paths() == paths
    assert clipboard.is_cut(paths)
    clipboard.set_paths(paths)
    assert not clipboard.is_cut(paths)
