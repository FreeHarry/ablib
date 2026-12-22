"""Tests for the :mod:`ablib.ui` package functions."""

from typing import cast

import wx

from ablib.ui import top_window


def test_top_window_is_the_apps_top_window() -> None:
    app = cast("wx.App", wx.GetApp() or wx.App())
    frame = wx.Frame(None, title="Fictional main window")
    app.SetTopWindow(frame)
    try:
        assert top_window() is frame
    finally:
        frame.Destroy()
