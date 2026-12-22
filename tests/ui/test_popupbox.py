"""Tests for :mod:`ablib.ui.popupbox`."""

import pytest
import wx

from ablib.ui import popupbox
from tests.ui.conftest import FakeEvent, as_event, fake_event, gone, modal, pump

CHOICES = ["one", "two", "three", "four", "five"]


def items(box: popupbox.ListBox) -> list[str]:
    return list(box.lb.GetItems())


def test_screen_rect(frame: wx.Frame) -> None:
    frame.SetRect(wx.Rect(10, 10, 100, 50))
    rect = popupbox.get_screen_rect_to_windows(frame)
    assert rect.width >= 100


def test_filter_and_selection(frame: wx.Frame) -> None:
    box = popupbox.ListBox(frame, CHOICES, show_searchctrl=True)
    assert items(box) == CHOICES
    box.sctrl.SetValue("t")
    assert pump(lambda: items(box) == ["two", "three"])
    box.lb.SetSelection(1)
    box.list_box(fake_event(wx.MouseEvent))
    assert box.get_selection() == 2
    assert box.get_string_selection() == "three"
    assert pump(lambda: gone(box))


def test_cancel_filter(frame: wx.Frame) -> None:
    box = popupbox.ListBox(frame, CHOICES, rect=frame.GetRect())
    box.sctrl.SetValue("f*")
    assert pump(lambda: items(box) == ["four", "five"])
    for _ in range(2):
        evt = wx.CommandEvent(wx.wxEVT_SEARCHCTRL_CANCEL_BTN, box.sctrl.GetId())
        box.sctrl.GetEventHandler().ProcessEvent(evt)
    assert pump(lambda: items(box) == CHOICES)
    box.Destroy()


def test_no_selection(frame: wx.Frame) -> None:
    box = popupbox.ListBox(frame, CHOICES)
    box.sctrl.SetValue("no match")
    assert pump(lambda: items(box) == [])
    assert modal(box, lambda: box.list_box(fake_event(wx.MouseEvent))) == 0
    assert box.get_selection() == wx.NOT_FOUND
    assert box.get_string_selection() == ""


def test_string_selection_before_any_choice(frame: wx.Frame) -> None:
    box = popupbox.ListBox(frame, CHOICES)
    assert box.get_string_selection() == ""
    box.Destroy()


def test_close_event_ends_modal(frame: wx.Frame) -> None:
    box = popupbox.ListBox(frame, CHOICES)
    assert modal(box, lambda: box.Close()) == 0


def test_keys_and_mouse(frame: wx.Frame) -> None:
    box = popupbox.ListBox(frame, CHOICES * 10)
    evt = FakeEvent(GetKeyCode=ord("a"))
    box.keystroke_all(as_event(wx.KeyEvent, evt))
    assert evt.skipped
    for rotation in (120, -120):
        box.mouse_wheel_event(
            fake_event(
                wx.MouseEvent, GetWheelRotation=rotation, GetLinesPerAction=3
            )
        )
    box.idle(fake_event(wx.IdleEvent))

    def escape() -> None:
        box.keystroke_all(fake_event(wx.KeyEvent, GetKeyCode=wx.WXK_ESCAPE))

    assert modal(box, escape) == 0


def test_capture_lost_closes(frame: wx.Frame) -> None:
    box = popupbox.ListBox(frame, CHOICES)
    box.capturemouse = True
    box.mouse_capture_lost(fake_event(wx.MouseCaptureLostEvent))
    assert not box.capturemouse
    assert pump(lambda: gone(box))


def test_idle_captures_clicks_outside(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    box = popupbox.ListBox(frame, CHOICES, rect=wx.Rect(100, 100, 50, 50))
    box.Show()

    class MouseState:
        def LeftIsDown(self) -> bool:  # noqa: N802 - mirrors the wx API
            return True

        def GetX(self) -> int:  # noqa: N802 - mirrors the wx API
            return 0

        def GetY(self) -> int:  # noqa: N802 - mirrors the wx API
            return 0

    monkeypatch.setattr(wx, "GetMouseState", MouseState)
    monkeypatch.setattr(box.lb, "HasCapture", lambda: True)
    box.idle(fake_event(wx.IdleEvent))
    assert box.capturemouse
    released = []
    monkeypatch.setattr(box.lb, "ReleaseMouse", lambda: released.append(1))
    box.Close()
    assert released == [1]
