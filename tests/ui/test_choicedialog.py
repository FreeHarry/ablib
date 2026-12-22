"""Tests for :mod:`ablib.ui.choicedialog`."""

import pytest
import wx

from ablib.ui import choicedialog
from tests.ui.conftest import click, gone, modal, pump

CHOICES = ["Africa", "Europe", "America", "Asia", 5]


def test_selection(frame: wx.Frame) -> None:
    dlg = choicedialog.ChoiceDialog(frame, "Title", "Continents", CHOICES)
    assert dlg.st1.GetLabel() == "Continents"
    dlg.set_selection([1, 4])
    assert list(dlg.get_selection()) == [1, 4]
    assert dlg.get_selection_objects() == ["Europe", 5]


@pytest.mark.parametrize(
    ("control", "event_type", "result"),
    [
        ("btn_ok", wx.wxEVT_BUTTON, wx.ID_OK),
        ("lb1", wx.wxEVT_LISTBOX_DCLICK, wx.ID_OK),
        ("btn_close", wx.wxEVT_BUTTON, wx.ID_CANCEL),
    ],
)
def test_modal_results(
    frame: wx.Frame, control: str, event_type: int, result: int
) -> None:
    dlg = choicedialog.ChoiceDialog(frame, "Title", size=(100, 50))
    assert not hasattr(dlg, "st1")
    assert modal(dlg, lambda: click(getattr(dlg, control), event_type)) == (
        result
    )


def test_close_without_modal(frame: wx.Frame) -> None:
    dlg = choicedialog.ChoiceDialog(frame, "Title")
    click(dlg.btn_close)
    assert pump(lambda: gone(dlg))
