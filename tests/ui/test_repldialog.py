"""Tests for :mod:`ablib.ui.repldialog`."""

import pytest
import wx

from ablib.ui import repldialog
from tests.ui.conftest import click, gone, modal, pump


@pytest.mark.parametrize(
    ("button", "result"),
    [
        ("btn1", wx.ID_YES),
        ("btn2", wx.ID_YESTOALL),
        ("btn3", wx.ID_NO),
        ("btn4", wx.ID_NOTOALL),
    ],
)
def test_buttons(frame: wx.Frame, button: str, result: int) -> None:
    dlg = repldialog.ReplDialog(frame, "Replace?", msg="Replace a with b?")
    assert modal(dlg, lambda: click(getattr(dlg, button))) == result


def test_cancel_and_message(frame: wx.Frame) -> None:
    dlg = repldialog.ReplDialog(
        frame, "Replace?", size=wx.Size(300, 200), buttontext="ABCD"
    )
    assert dlg.btn4.GetLabel() == "D"
    dlg.set_message("New message")
    assert dlg.st1.GetLabel() == "New message"
    assert modal(dlg, lambda: dlg.Close()) == wx.ID_CANCEL


def test_close_without_modal(frame: wx.Frame) -> None:
    dlg = repldialog.ReplDialog(frame, "Replace?")
    click(dlg.btn1)
    assert pump(lambda: gone(dlg))
