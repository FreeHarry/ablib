"""Tests for ``ablib.ui.busywin``."""

import wx

from ablib.ui import busywin
from tests.ui.conftest import private, pump


def exists(win):
    return bool(win) and win in wx.GetTopLevelWindows()


def test_busy_window_closes_at_timeout(frame):
    win = busywin.BusyWindow(frame, "Working", timeout=0.5, transparency=200)
    assert win.st1.GetLabel() == "Working"
    assert win.IsShown()
    assert pump(lambda: not exists(win))


def test_busy_window_positions(frame):
    win = busywin.BusyWindow(frame, "At", pos=wx.Point(10, 20))
    assert win.GetPosition() == wx.Point(10, 20)
    win.Destroy()
    win = busywin.BusyWindow(None, "Mouse", show2mouse=True, border=0)
    assert win.IsShown()
    win.Destroy()


def test_busy_window_closes_on_losing_focus(frame):
    win = busywin.BusyWindow(frame, "Focus", close_on_loosing_focus=True)
    evt = wx.FocusEvent(wx.wxEVT_KILL_FOCUS, win.st1.GetId())
    win.st1.GetEventHandler().ProcessEvent(evt)
    assert pump(lambda: not exists(win))


def test_blocking_busy_window(frame):
    win = busywin.BusyWindow(frame, "Modal", timeout=0.5, blocking=True)
    assert pump(lambda: not exists(win))


def test_yield_errors_are_logged(frame, monkeypatch, caplog):
    win = busywin.BusyWindow(frame, "Log")
    monkeypatch.setattr(wx, "GetApp", lambda: None)
    with caplog.at_level("DEBUG", logger="ablib.ui.busywin"):
        private(win, "yield")()
    assert "SafeYield" in caplog.text
    win.Destroy()
