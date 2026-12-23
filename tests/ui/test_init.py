"""Tests for the :mod:`ablib.ui` package functions."""

from collections.abc import Callable
from typing import cast

import pytest
import wx

from ablib.ui import (
    checkdialog,
    choicedialog,
    finddialog,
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
