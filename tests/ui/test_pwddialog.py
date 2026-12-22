"""Tests for :mod:`ablib.ui.pwddialog`."""

import wx

from ablib.ui import pwddialog
from tests.ui.conftest import click, gone, modal, pump


def test_toggle_visibility(frame: wx.Frame) -> None:
    field = pwddialog.PwdField(frame, "secret", show_pwd=True)
    assert field.pwd_view2.IsShown()
    assert field.get_password() == "secret"
    field.pwd_view2.SetValue("changed")
    click(field.show_pwd_btn, wx.wxEVT_TOGGLEBUTTON, 1)
    assert field.pwd_view1.IsShown()
    assert field.get_password() == "changed"
    click(field.show_pwd_btn, wx.wxEVT_TOGGLEBUTTON, 0)
    assert field.pwd_view2.GetValue() == "changed"
    field.set_password("x")
    assert field.get_password() == "x"


def test_field_initial_size(frame: wx.Frame) -> None:
    field = pwddialog.PwdField(frame)
    assert field.GetSize() == field.GetBestSize()
    assert field.GetSize().width > field.show_pwd_btn.GetSize().width
    wide = pwddialog.PwdField(frame, size=wx.Size(400, -1))
    assert wide.GetSize() == wx.Size(400, wide.GetBestSize().height)


def test_dialog(frame: wx.Frame) -> None:
    dlg = pwddialog.PwdDialog(frame, "Password", "secret", "Enter it")
    assert dlg.msgbox.GetLabel() == "Enter it"
    dlg.show_cancel_button()
    dlg.show_ok_button(False)
    dlg.set_ok_button_text("Unlock")
    assert dlg.okbut.GetLabel() == "Unlock"
    dlg.set_password("other")
    assert dlg.get_password() == "other"


def test_modal_results(frame: wx.Frame) -> None:
    dlg = pwddialog.PwdDialog(frame, "Password", pos=wx.Point(1, 1))
    assert not hasattr(dlg, "msgbox")
    assert modal(dlg, lambda: click(dlg.okbut)) == wx.ID_OK
    dlg = pwddialog.PwdDialog(frame, "Password")
    view = dlg.pwd_field.pwd_view1
    assert modal(dlg, lambda: click(view, wx.wxEVT_TEXT_ENTER)) == wx.ID_OK
    dlg = pwddialog.PwdDialog(frame, "Password")
    assert modal(dlg, lambda: click(dlg.cancelbut)) == wx.ID_CANCEL


def test_close_without_modal(frame: wx.Frame) -> None:
    dlg = pwddialog.PwdDialog(frame, "Password")
    click(dlg.okbut)
    assert pump(lambda: gone(dlg))
