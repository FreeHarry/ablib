"""Tests for :mod:`ablib.ui.regexinfo`."""

import pytest
import wx

from ablib.ui import regexinfo
from tests.ui.conftest import FakeEvent, as_event, fake_event, gone, modal, pump


@pytest.mark.parametrize("dark", [True, False])
def test_re_info(
    monkeypatch: pytest.MonkeyPatch, wx_app: wx.App, dark: bool
) -> None:
    monkeypatch.setattr(regexinfo.theme, "is_dark", lambda: dark)
    info = regexinfo.get_re_info()
    assert f"color-scheme: {'dark' if dark else 'light'}" in info
    assert "$" not in info.split("<tbody>")[0]


def test_info_dialog(frame: wx.Frame) -> None:
    dlg = regexinfo.InfoDialog(frame)
    evt = FakeEvent(GetKeyCode=ord("a"))
    dlg.keystroke_all(as_event(wx.KeyEvent, evt))
    assert evt.skipped

    def escape() -> None:
        dlg.keystroke_all(fake_event(wx.KeyEvent, GetKeyCode=wx.WXK_ESCAPE))

    assert modal(dlg, escape) == 0
    escape()
    assert pump(lambda: gone(dlg))


def test_info_button(frame: wx.Frame) -> None:
    button = regexinfo.InfoButton(frame)
    button.mouse_motion_event(fake_event(wx.MouseEvent, Moving=True))
    button.mouse_motion_event(fake_event(wx.MouseEvent, Moving=False))
    button.show_regex_help(fake_event(wx.MouseEvent))
    dlg = button.dlg
    assert dlg is not None
    assert dlg.IsShown()
    button.show_regex_help(fake_event(wx.MouseEvent))
    assert button.dlg is dlg
