"""Tests for the :mod:`ablib.ui` package functions."""

from collections.abc import Callable
from typing import cast

import pytest
import wx

from ablib.ui import (
    checkdialog,
    choicedialog,
    finddialog,
    is_reachable,
    pwddialog,
    return_code,
    scrollmsgdialog,
    stc,
    top_window,
)
from tests.ui.conftest import modal

DIALOGS: list[Callable[[wx.Window | None], wx.Dialog]] = [
    lambda parent: checkdialog.CheckDialog(parent, "Title", "Text", ["a"]),
    lambda parent: choicedialog.ChoiceDialog(parent, "Title", "Text", ["a"]),
    lambda parent: finddialog.TextEditDialog(parent, "Title", "Text"),
    lambda parent: pwddialog.PwdDialog(parent, "Title"),
    lambda parent: scrollmsgdialog.ScrolledMessageDialog(parent, "Title"),
    lambda parent: stc.CalcDlg(parent, "Title"),
]


def test_top_window_is_the_apps_top_window() -> None:
    app = cast("wx.App", wx.GetApp() or wx.App())
    frame = wx.Frame(None, title="Fictional main window")
    app.SetTopWindow(frame)
    try:
        assert top_window() is frame
    finally:
        frame.Destroy()


def test_return_code() -> None:
    assert return_code(wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_OK)) == wx.ID_OK
    assert return_code(wx.CloseEvent(wx.wxEVT_CLOSE_WINDOW)) == wx.ID_CANCEL


@pytest.mark.parametrize(
    ("x", "y", "width", "reachable"),
    [
        (40, 30, 400, True),
        (-8, -8, 400, True),
        (-250, 30, 400, True),
        (-350, 30, 400, False),  # only a strip at the left edge
        (40, -100, 400, False),  # title bar above the monitor
        (0, 0, 60, True),  # narrow, but completely visible
        (90000, 0, 400, False),
    ],
)
def test_is_reachable(
    frame: wx.Frame, x: int, y: int, width: int, reachable: bool
) -> None:
    area = wx.Display(0).GetClientArea()
    pos = (area.x + frame.FromDIP(x), area.y + frame.FromDIP(y))
    size = frame.FromDIP(wx.Size(width, 300))
    assert is_reachable(frame, pos, size) == reachable


def test_title_bar_at_the_bottom_edge_is_not_reachable(frame: wx.Frame) -> None:
    area = wx.Display(0).GetClientArea()
    assert not is_reachable(frame, (area.x, area.bottom - 3), (400, 300))


@pytest.mark.parametrize("with_parent", [True, False])
@pytest.mark.parametrize("make", DIALOGS)
def test_closed_modal_dialog_is_cancelled(
    frame: wx.Frame,
    make: Callable[[wx.Window | None], wx.Dialog],
    with_parent: bool,
) -> None:
    cast("wx.App", wx.GetApp()).SetTopWindow(frame)
    dlg = make(frame if with_parent else None)
    assert modal(dlg, dlg.Close) == wx.ID_CANCEL
    dlg.Destroy()
