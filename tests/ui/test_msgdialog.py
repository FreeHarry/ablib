"""Tests for :mod:`ablib.ui.msgdialog`."""

import pytest
import wx

from ablib.ui import msgdialog
from tests.ui.conftest import (
    FakeEvent,
    as_event,
    click,
    fake_event,
    gone,
    modal,
    pump,
)

EXTRA_ID = 7777


def buttons(dlg: wx.Dialog) -> dict[int, str]:
    return {
        child.GetId(): child.GetLabel()
        for child in dlg.GetChildren()
        if isinstance(child, wx.Button)
    }


def make(
    frame: wx.Frame,
    mutually_exclusive: bool = False,
    style: int = wx.OK | wx.CANCEL,
) -> msgdialog.MsgDlg:
    return msgdialog.MsgDlg(
        frame,
        "A fictional message",
        "Info",
        checks=[("Save", True), ("Delete", False), ("Load", True)],
        extra_buttons=[(EXTRA_ID, "Extra"), None, (1, None)],
        mutually_exclusive=mutually_exclusive,
        style=style,
    )


def test_all_buttons(frame: wx.Frame) -> None:
    dlg = make(
        frame,
        style=wx.OK
        | wx.YES_NO
        | wx.CANCEL
        | wx.HELP
        | wx.CENTRE
        | wx.STAY_ON_TOP
        | wx.ICON_INFORMATION
        | wx.NO_DEFAULT,
    )
    assert set(buttons(dlg)) == {
        EXTRA_ID,
        wx.ID_HELP,
        wx.ID_OK,
        wx.ID_YES,
        wx.ID_NO,
        wx.ID_CANCEL,
    }
    assert dlg.HasFlag(wx.STAY_ON_TOP)
    dlg.set_buttons_style(wx.BU_EXACTFIT, wx.ALIGN_LEFT)
    dlg.set_buttons_style()


@pytest.mark.parametrize(
    ("style", "bitmap"),
    [
        (wx.ICON_NONE, None),
        (wx.ICON_ERROR | wx.OK_DEFAULT | wx.OK, wx.ART_ERROR),
        (wx.ICON_QUESTION | wx.YES_NO | wx.YES_DEFAULT, wx.ART_QUESTION),
        (wx.CANCEL | wx.CANCEL_DEFAULT, wx.ART_INFORMATION),
    ],
)
def test_bitmaps(frame: wx.Frame, style: int, bitmap: str | None) -> None:
    dlg = msgdialog.MsgDlg(frame, "", style=style, bmp=bitmap)
    panels = [c for c in dlg.GetChildren() if isinstance(c, wx.Panel)]
    assert len(panels) == (bitmap is not None)
    assert not [c for c in dlg.GetChildren() if isinstance(c, wx.StaticText)]


def test_checkboxes(frame: wx.Frame) -> None:
    dlg = make(frame)
    assert dlg.get_check_states() == [True, False, True]
    assert dlg.get_check_box_state(1) is False
    assert dlg.get_check_box(9) is None
    with pytest.raises(AttributeError):
        dlg.get_check_box_state(9)
    box = dlg.get_check_box(1)
    assert box is not None
    box.SetValue(True)
    dlg.check_box(
        fake_event(wx.CommandEvent, IsChecked=True, GetEventObject=box)
    )
    assert dlg.get_check_states() == [True, True, True]


def test_mutually_exclusive_checkboxes(frame: wx.Frame) -> None:
    dlg = make(frame, mutually_exclusive=True)
    dlg.check_box(fake_event(wx.CommandEvent, IsChecked=False))
    box = dlg.get_check_box(1)
    assert box is not None
    box.SetValue(True)
    dlg.check_box(
        fake_event(
            wx.CommandEvent, IsChecked=True, GetEventObject=dlg.get_check_box(1)
        )
    )
    assert dlg.get_check_states() == [False, True, False]


@pytest.mark.parametrize("button_id", [EXTRA_ID, wx.ID_OK, wx.ID_CANCEL])
def test_modal_results(frame: wx.Frame, button_id: int) -> None:
    dlg = make(frame)
    assert modal(dlg, lambda: click(dlg.FindWindowById(button_id, dlg))) == (
        button_id
    )


def test_escape_closes(frame: wx.Frame) -> None:
    dlg = make(frame)

    def escape() -> None:
        evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
        evt.SetKeyCode(wx.WXK_ESCAPE)
        dlg.ProcessEvent(evt)

    def other_key() -> None:
        evt = FakeEvent(GetKeyCode=ord("a"))
        dlg.keystroke_all(as_event(wx.KeyEvent, evt))
        assert evt.skipped

    assert modal(dlg, other_key, escape) == wx.ID_CANCEL


def test_close_without_modal(frame: wx.Frame) -> None:
    dlg = make(frame)
    click(dlg.FindWindowById(wx.ID_OK, dlg))
    assert pump(lambda: gone(dlg))
