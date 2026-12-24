"""Tests for :mod:`ablib.ui.statusbar`."""

import pytest
import wx

from ablib.ui import statusbar, theme
from ablib.ui.scaling import dlu
from tests.ui.conftest import FakeEvent, as_event, fake_event, pump


@pytest.fixture
def bar(frame: wx.Frame) -> statusbar.Statusbar:
    sb = statusbar.Statusbar(frame, 2, [300, -1], state=True)
    frame.SetStatusBar(sb)
    frame.SetSize(600, 200)
    frame.Show()
    pump(timeout=0.2)
    return sb


def test_state_field(bar: statusbar.Statusbar) -> None:
    assert bar.GetFieldsCount() == 3
    bar.reposition()
    panel = bar.get_state_panel()
    rect = panel.GetRect()
    assert rect.width == rect.height
    assert not panel.AcceptsFocus()
    assert not panel.AcceptsFocusFromKeyboard()
    assert rect == bar.GetFieldRect(2).Deflate(bar.FromDIP(2))
    panel.Refresh()
    panel.Update()


def test_states(bar: statusbar.Statusbar) -> None:
    panel = bar.get_state_panel()
    bar.set_state(False)
    assert panel.get_colour() == statusbar.default_state_colour(False)
    bar.set_state(True)
    assert panel.get_colour() == statusbar.default_state_colour(True)
    bar.set_state(True, wx.BLUE)
    assert panel.get_colour() == wx.BLUE


@pytest.mark.parametrize("dark", [True, False])
def test_default_state_colours(
    monkeypatch: pytest.MonkeyPatch, wx_app: wx.App, dark: bool
) -> None:
    monkeypatch.setattr(theme, "is_dark", lambda: dark)
    ready = statusbar.default_state_colour(True)
    working = statusbar.default_state_colour(False)
    if dark:
        assert (ready, working) == (wx.Colour("#3CB371"), wx.Colour("#FF7373"))
    else:
        assert (ready, working) == (wx.GREEN, wx.RED)


def test_children(bar: statusbar.Statusbar) -> None:
    gauge = bar.set_child(1, wx.Gauge(bar))
    with pytest.raises(statusbar.StatusbarError, match="already a child"):
        bar.set_child(1, wx.Gauge(bar))
    for field in (2, -1):
        with pytest.raises(statusbar.StatusbarError, match="invalid field"):
            bar.set_child(field, wx.Gauge(bar))
    sizer = wx.BoxSizer()
    sizer.Add(wx.StaticText(bar, label="in sizer"))
    bar.set_child(0, sizer)
    assert bar.get_child(1) is gauge
    bar.reposition()
    assert gauge.GetRect() == bar.GetFieldRect(1)
    rect = bar.GetFieldRect(1)
    point = wx.Point(rect.x + 1, rect.y + 1)
    assert bar.get_field_to_point(point) == 1
    assert bar.get_child_to_point(point) is gauge
    assert bar.get_field_to_point(wx.Point(-5, -5)) is None
    bar.show_children(0, 1, state=False)
    assert not gauge.IsShown()
    bar.show_children(0, 1)
    assert gauge.IsShown()


def test_missing_child(frame: wx.Frame) -> None:
    sb = statusbar.Statusbar(frame)
    with pytest.raises(statusbar.StatusbarError, match="hasn't a child"):
        sb.get_child(0)
    with pytest.raises(statusbar.StatusbarError, match="wasn't set"):
        sb.set_state(True)


def test_fit_fields(bar: statusbar.Statusbar) -> None:
    bar.SetStatusText("A fictional status", 0)
    bar.set_child(1, wx.Gauge(bar, size=(50, 10)))
    bar.fit_fields(0, 1, space=0)
    assert bar.widths[0] == bar.GetTextExtent("A fictional status").Width
    assert bar.widths[1] == 50
    bar.fit_fields(0, minsize=400)
    assert bar.widths[0] == 400
    bar.fit_fields(0, maxsize=10)
    assert bar.widths[0] == 10


def test_fit_fields_default_space(bar: statusbar.Statusbar) -> None:
    bar.SetStatusText("Id: 1", 0)
    bar.set_child(1, wx.Gauge(bar, size=(50, 10)))
    bar.fit_fields(0, 1)
    space = dlu(bar, 5)
    assert space > 5
    assert bar.widths[0] == bar.GetTextExtent("Id: 1").Width + space
    assert bar.widths[1] == 50 + space


def test_fit_fields_repeatedly(bar: statusbar.Statusbar) -> None:
    sizer = wx.BoxSizer()
    sizer.Add(wx.StaticText(bar, label="in sizer"))
    width = sizer.GetMinSize().Width
    bar.set_child(0, sizer)
    gauge = bar.set_child(1, wx.Gauge(bar, size=(50, 10)))
    for _i in range(3):
        bar.fit_fields(0, 1, space=20)
        bar.reposition()
        assert bar.widths[:2] == [width + 20, 70]
        assert gauge.GetRect() == bar.GetFieldRect(1)


@pytest.mark.parametrize("space", [0, 5, 20])
def test_fit_fields_explicit_space(
    bar: statusbar.Statusbar, space: int
) -> None:
    bar.SetStatusText("Id: 1", 0)
    bar.fit_fields(0, space=space)
    assert bar.widths[0] == bar.GetTextExtent("Id: 1").Width + space


def test_size_events(bar: statusbar.Statusbar) -> None:
    evt = FakeEvent()
    bar.size_change(as_event(wx.SizeEvent, evt))
    assert bar.size_changed
    assert evt.skipped
    bar.idle(fake_event(wx.IdleEvent))
    assert not bar.size_changed
    bar.idle(FakeEvent())
