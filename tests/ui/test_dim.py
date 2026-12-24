"""Tests for :mod:`ablib.ui.dim`."""

from collections.abc import Iterator

import pytest
import wx
from wx import aui

from ablib.ui import dim
from tests.ui.conftest import gone, private, pump


@pytest.fixture
def area(wx_app: wx.App) -> wx.Rect:
    return wx.Display(0).GetClientArea()


def test_ids(frame: wx.Frame) -> None:
    dims = dim.Dimension()
    panel = wx.Panel(frame)
    assert dims.get_id2win(frame) == dims.get_id2win(frame)
    assert dims.get_id2win(panel) != dims.get_id2win(frame)
    assert not dims.has_dim(frame)
    assert dims.get_dim(frame) is None
    with pytest.raises(TypeError, match="not supported"):
        dims.save_dim(panel)


def test_save_and_load_frame(frame: wx.Frame, area: wx.Rect) -> None:
    frame.SetSize(area.x + 10, area.y + 20, 300, 200)
    dims = dim.Dimension()
    dims.save_dim(frame)
    dimension = dims.get_dim(frame)
    assert isinstance(dimension, list)
    monitor, rect, maximized = dimension
    assert (monitor, rect[2:], maximized) == (0, [300, 200], False)

    copy = dim.Dimension(dims)
    frame.SetSize(400, 300)
    copy.load_dim(frame)
    assert frame.GetSize() == wx.Size(300, 200)


def test_load_limits_and_centres(
    frame: wx.Frame, area: wx.Rect, monkeypatch: pytest.MonkeyPatch
) -> None:
    dims = dim.Dimension()
    idn = dims.get_id2win(frame)
    # Old format without monitor, larger than the display and off screen
    dims[idn] = [[-5000, -5000, area.width + 50, area.height + 50], False]
    dims.load_dim(frame)
    assert frame.GetSize() == area.GetSize()
    # Unknown monitor: the primary one is used; too small: the minimum
    frame.SetMinSize((220, 210))
    dims[idn] = [9, [area.x + 1, area.y + 1, 50, 50], True]
    # On Windows, maximising a hidden window changes its size at once
    maximized = []
    monkeypatch.setattr(frame, "Maximize", lambda *a: maximized.append(a))
    dims.load_dim(frame)
    assert frame.GetSize() == wx.Size(220, 210)
    assert len(maximized) == 1


def test_fit_if_not_exist(frame: wx.Frame) -> None:
    dims = dim.Dimension()
    dims.load_dim(frame, fit_if_not_exist=True)
    sizer = wx.BoxSizer()
    sizer.Add(wx.Panel(frame, size=(150, 140)))
    frame.SetSizer(sizer)
    dims.load_dim(frame, fit_if_not_exist=True)
    assert frame.GetClientSize() == wx.Size(150, 140)
    assert not dims.has_dim(frame)


def test_auto_save_on_close(frame: wx.Frame) -> None:
    dims = dim.Dimension()
    dims.load_dim(frame, auto_save_with_close_event=True)
    assert not dims.has_dim(frame)
    frame.ProcessEvent(wx.CloseEvent(wx.wxEVT_CLOSE_WINDOW, frame.GetId()))
    assert dims.has_dim(frame)


def test_close_event_is_bound_once(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    dims = dim.Dimension()
    dims.save_dim(frame)
    bound = []
    monkeypatch.setattr(frame, "Bind", lambda *args: bound.append(args))
    for _i in range(3):
        dims.load_dim(frame, auto_save_with_close_event=True)
    assert len(bound) == 1


def test_close_after_remove(frame: wx.Frame) -> None:
    dims = dim.Dimension()
    dims.load_dim(frame, auto_save_with_close_event=True)
    dims.remove_dim(frame)
    frame.Close()
    assert pump(lambda: gone(frame))
    assert not dims.has_dim(frame)


@pytest.mark.parametrize("ratio", [-1, 100])
def test_invalid_visible_ratio(wx_app: wx.App, ratio: float) -> None:
    is_visible = private(dim.Dimension(), "is_rect_visible_on_display")
    rect = wx.Rect(0, 0, 10, 10)
    assert is_visible(rect, rect, 0)
    with pytest.raises(ValueError, match="ratio"):
        is_visible(rect, rect, ratio)


def test_maximized_frame_is_restored(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    monkeypatch.setattr(frame, "IsIconized", lambda: True)
    monkeypatch.setattr(frame, "Iconize", calls.append)
    monkeypatch.setattr(frame, "IsMaximized", lambda: True)
    monkeypatch.setattr(frame, "Maximize", calls.append)
    dims = dim.Dimension()
    dims.save_dim(frame)
    assert calls == [False, False]
    dimension = dims.get_dim(frame)
    assert isinstance(dimension, list)
    assert dimension[2] is True
    dims.load_dim(frame)
    assert calls[-1] is True


@pytest.fixture
def splitter(frame: wx.Frame) -> wx.SplitterWindow:
    win = wx.SplitterWindow(frame)
    win.SplitVertically(wx.Panel(win), wx.Panel(win), 50)
    frame.SetSize(400, 300)
    frame.Show()
    return win


def test_splitter(splitter: wx.SplitterWindow) -> None:
    dims = dim.Dimension()
    dims.save_dim(splitter)
    dimension = dims.get_dim(splitter)
    assert isinstance(dimension, list)
    rect, mode, sashpos, is_split = dimension
    assert (mode, sashpos, is_split) == (wx.SPLIT_VERTICAL, 50, True)

    # Unsplit keeps the last sash position
    dims[dims.get_id2win(splitter)] = [rect, mode, 80, False]
    dims.load_dim(splitter)
    assert not splitter.IsSplit()
    dims.save_dim(splitter)
    assert (dims.get_dim(splitter) or [])[2:] == [80, False]

    # Not split, stays single
    dims.load_dim(splitter)
    assert not splitter.IsSplit()

    # Split again with the saved mode
    pane2 = wx.Panel(splitter)
    splitter.SplitHorizontally(splitter.GetWindow1(), pane2, 30)
    dims[dims.get_id2win(splitter)] = [rect, wx.SPLIT_VERTICAL, 60, True]
    dims.load_dim(splitter)
    assert splitter.GetSplitMode() == wx.SPLIT_VERTICAL


@pytest.fixture
def manager(frame: wx.Frame) -> Iterator[aui.AuiManager]:
    mgr = aui.AuiManager(frame)
    mgr.AddPane(wx.Panel(frame), aui.AuiPaneInfo().Name("one").Caption("A;B"))
    mgr.Update()
    yield mgr
    mgr.UnInit()


def test_aui_manager(manager: aui.AuiManager) -> None:
    dims = dim.Dimension()
    dims.save_dim(manager)
    perspective = dims.get_dim(manager)
    assert isinstance(perspective, str)
    assert "name=one" in perspective
    assert "caption=" in perspective

    dims = dim.Dimension(cleaning_perspective_attr=["caption"])
    dims.save_dim(manager)
    perspective = dims.get_dim(manager)
    assert isinstance(perspective, str)
    assert "caption=" not in perspective
    assert "name=one" in perspective
    dims.load_dim(manager, upd_aui_perspective=True)


def test_aui_manager_fit_if_not_exist(manager: aui.AuiManager) -> None:
    # The managed frame's sizer is the AuiManager's own layout
    frame = manager.GetManagedWindow()
    assert frame.GetMinSize() == wx.DefaultSize
    dims = dim.Dimension()
    dims.load_dim(manager, fit_if_not_exist=True)
    assert frame.GetMinSize() != wx.DefaultSize
    assert not dims.has_dim(manager)


def test_remove(frame: wx.Frame, splitter: wx.SplitterWindow) -> None:
    dims = dim.Dimension()
    dims.save_dim(frame)
    dims.save_dim(splitter)
    dims.remove_dim(exclude=[splitter])
    assert not dims.has_dim(frame)
    assert dims.has_dim(splitter)
    dims.remove_dim(splitter)
    assert not dims


def test_clean_last_attribute_of_a_pane() -> None:
    clean = private(dim.Dimension(), "clean_perspective")
    data = r"layout2|name=a;caption=A\;\|x|name=b;caption=B;dir=4|size=1|"
    expected = "layout2|name=a|name=b;dir=4|size=1|"
    assert clean(data, "caption") == expected
