"""Tests for :mod:`ablib.ui.busywin`."""

import pytest
import wx

from ablib.ui import busywin
from tests.ui.conftest import private, pump


def exists(win: wx.Window | None) -> bool:
    return bool(win) and win in wx.GetTopLevelWindows()


def test_busy_window_closes_at_timeout(frame: wx.Frame) -> None:
    win = busywin.BusyWindow(frame, "Working", timeout=0.5, transparency=200)
    assert win.st1.GetLabel() == "Working"
    assert win.IsShown()
    assert pump(lambda: not exists(win))


def test_busy_window_positions(frame: wx.Frame) -> None:
    win = busywin.BusyWindow(frame, "At", pos=wx.Point(10, 20))
    assert win.GetPosition() == wx.Point(10, 20)
    win.Destroy()
    win = busywin.BusyWindow(None, "Mouse", show2mouse=True, border=0)
    assert win.IsShown()
    win.Destroy()


def test_busy_window_closes_on_losing_focus(frame: wx.Frame) -> None:
    win = busywin.BusyWindow(frame, "Focus", close_on_loosing_focus=True)
    evt = wx.FocusEvent(wx.wxEVT_KILL_FOCUS, win.st1.GetId())
    win.st1.GetEventHandler().ProcessEvent(evt)
    assert pump(lambda: not exists(win))


def test_blocking_busy_window(frame: wx.Frame) -> None:
    win = busywin.BusyWindow(frame, "Modal", timeout=0.5, blocking=True)
    assert pump(lambda: not exists(win))


def test_destroyed_before_timeout(
    frame: wx.Frame, capsys: pytest.CaptureFixture[str]
) -> None:
    win = busywin.BusyWindow(frame, "Destroyed", timeout=0.5)
    win.Destroy()
    pump(timeout=1.2)
    assert "RuntimeError" not in capsys.readouterr().err


def test_yield_errors_are_logged(
    frame: wx.Frame,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    win = busywin.BusyWindow(frame, "Log")

    def failing(*args: object, **kwargs: object) -> None:
        raise RuntimeError("SafeYield failed")

    monkeypatch.setattr(wx, "SafeYield", failing)
    with caplog.at_level("DEBUG", logger="ablib.ui.busywin"):
        private(win, "yield")()
    assert "SafeYield" in caplog.text
    win.Destroy()
