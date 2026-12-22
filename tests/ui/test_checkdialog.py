"""Tests for :mod:`ablib.ui.checkdialog` and :mod:`ablib.ui.checklist`."""

import wx

from ablib.ui import checkdialog, checklist
from tests.ui.conftest import FakeEvent, as_event, click, gone, modal, pump

CHOICES = ["Africa", "Europe", "America", "Asia", 5]


def test_selection(frame: wx.Frame) -> None:
    dlg = checkdialog.CheckDialog(frame, "Title", "Continents", CHOICES)
    assert dlg.cb1.Get3StateValue() == wx.CHK_UNCHECKED
    dlg.set_selection([1, 4])
    assert dlg.get_selection() == [1, 4]
    assert dlg.get_selection_objects() == ["Europe", 5]
    assert dlg.cb1.Get3StateValue() == wx.CHK_UNDETERMINED
    dlg.set_selection(range(5))
    assert dlg.cb1.Get3StateValue() == wx.CHK_CHECKED
    pump(lambda: dlg.cb1.GetLabel() == "5|5")
    assert dlg.cb1.GetLabel() == "5|5"


def test_check_all_by_box(frame: wx.Frame) -> None:
    dlg = checkdialog.CheckDialog(frame, "Title", "Continents", CHOICES)
    click(dlg.cb1, wx.wxEVT_CHECKBOX, 1)
    assert dlg.get_selection() == [0, 1, 2, 3, 4]
    click(dlg.cb1, wx.wxEVT_CHECKBOX, 0)
    assert dlg.get_selection() == []


def test_select_hits(frame: wx.Frame) -> None:
    dlg = checkdialog.CheckDialog(frame, "Title", "Continents", CHOICES)
    dlg.select_to_pattern("", True)
    assert dlg.get_selection() == []
    dlg.sc1.SetValue("A*")
    click(dlg.btn_add)
    assert dlg.get_selection_objects() == ["Africa", "America", "Asia"]
    dlg.sc1.SetValue("*ca")
    click(dlg.btn_sub)
    assert dlg.get_selection_objects() == ["Asia"]
    click(dlg.sc1, wx.wxEVT_SEARCH)
    assert dlg.get_selection_objects() == ["Africa", "America", "Asia"]


def test_modal_results(frame: wx.Frame) -> None:
    dlg = checkdialog.CheckDialog(frame, "Title", "Text")
    assert dlg.choices == []
    assert modal(dlg, lambda: click(dlg.btn_ok)) == wx.ID_OK
    dlg = checkdialog.CheckDialog(frame, "Title", "Text")
    assert modal(dlg, lambda: click(dlg.btn_close)) == wx.ID_CANCEL
    dlg = checkdialog.CheckDialog(frame, "Title", "Text")
    click(dlg.btn_close)
    assert pump(lambda: gone(dlg))


# ============================================================================ #
# CheckList


def test_check_list(frame: wx.Frame) -> None:
    lst = checklist.CheckList(frame, choices=["a", "b", 3])
    assert lst.get_count() == 3
    assert lst.get_string(2) == "3"
    lst.set_checked_items([0, 2])
    assert lst.get_checked_items() == [0, 2]
    assert lst.get_checked_strings() == ["a", "3"]
    lst.check(0, False)
    assert not lst.is_checked(0)
    assert lst.get_item_window() is not None
    lst.SetSize(200, 100)
    lst.ProcessEvent(wx.SizeEvent(wx.Size(200, 100)))


def test_check_list_events(frame: wx.Frame) -> None:
    lst = checklist.CheckList(frame, choices=["a", "b"])
    received = []
    lst.Bind(wx.EVT_CHECKLISTBOX, lambda evt: received.append(evt.GetInt()))
    lst.CheckItem(1, True)
    assert pump(lambda: received == [1])

    events = []
    for key, index in [(wx.WXK_SPACE, 0), (wx.WXK_SPACE, -1), (ord("x"), 0)]:
        evt = FakeEvent(GetKeyCode=key, GetIndex=index)
        lst.key_down(as_event(wx.ListEvent, evt))
        events.append(evt.skipped)
    assert lst.is_checked(0)
    assert events == [False, True, True]
