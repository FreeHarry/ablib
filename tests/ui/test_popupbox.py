"""Tests for ``ablib.ui.popupbox``."""

import wx

from ablib.ui import popupbox
from tests.ui.conftest import FakeEvent, gone, modal, pump

CHOICES = ["one", "two", "three", "four", "five"]


def items(box):
    return list(box.lb.GetItems())


def test_screen_rect(frame):
    frame.SetRect(wx.Rect(10, 10, 100, 50))
    rect = popupbox.get_screen_rect_to_windows(frame)
    assert rect.width >= 100


def test_filter_and_selection(frame):
    box = popupbox.ListBox(frame, CHOICES, show_searchctrl=True)
    assert items(box) == CHOICES
    box.sctrl.SetValue("t")
    assert pump(lambda: items(box) == ["two", "three"])
    box.lb.SetSelection(1)
    box.list_box(FakeEvent())
    assert box.get_selection() == 2
    assert box.get_string_selection() == "three"
    assert pump(lambda: gone(box))


def test_cancel_filter(frame):
    box = popupbox.ListBox(frame, CHOICES, rect=frame.GetRect())
    box.sctrl.SetValue("f*")
    assert pump(lambda: items(box) == ["four", "five"])
    for _ in range(2):
        evt = wx.CommandEvent(wx.wxEVT_SEARCHCTRL_CANCEL_BTN, box.sctrl.GetId())
        box.sctrl.GetEventHandler().ProcessEvent(evt)
    assert pump(lambda: items(box) == CHOICES)
    box.Destroy()


def test_no_selection(frame):
    box = popupbox.ListBox(frame, CHOICES)
    box.sctrl.SetValue("no match")
    assert pump(lambda: items(box) == [])
    assert modal(box, lambda: box.list_box(FakeEvent())) == 0
    assert box.get_selection() == wx.NOT_FOUND
    assert box.get_string_selection() == ""


def test_keys_and_mouse(frame):
    box = popupbox.ListBox(frame, CHOICES * 10)
    evt = FakeEvent(GetKeyCode=ord("a"))
    box.keystroke_all(evt)
    assert evt.skipped
    for rotation in (120, -120):
        box.mouse_wheel_event(
            FakeEvent(GetWheelRotation=rotation, GetLinesPerAction=3)
        )
    box.idle(FakeEvent())

    def escape():
        box.keystroke_all(FakeEvent(GetKeyCode=wx.WXK_ESCAPE))

    assert modal(box, escape) == 0


def test_capture_lost_closes(frame):
    box = popupbox.ListBox(frame, CHOICES)
    box.capturemouse = True
    box.mouse_capture_lost(FakeEvent())
    assert not box.capturemouse
    assert pump(lambda: gone(box))


def test_idle_captures_clicks_outside(frame, monkeypatch):
    box = popupbox.ListBox(frame, CHOICES, rect=wx.Rect(100, 100, 50, 50))
    box.Show()

    class MouseState:
        def LeftIsDown(self):
            return True

        def GetX(self):
            return 0

        def GetY(self):
            return 0

    monkeypatch.setattr(wx, "GetMouseState", MouseState)
    monkeypatch.setattr(box.lb, "HasCapture", lambda: True)
    box.idle(FakeEvent())
    assert box.capturemouse
    released = []
    monkeypatch.setattr(box.lb, "ReleaseMouse", lambda: released.append(1))
    box.Close()
    assert released == [1]
