"""Tests for ``ablib.ui.regexinfo``."""

import pytest
import wx

from ablib.ui import regexinfo
from tests.ui.conftest import FakeEvent, gone, modal, pump


@pytest.mark.parametrize("dark", [True, False])
def test_re_info(monkeypatch, wx_app, dark):
    monkeypatch.setattr(regexinfo.theme, "is_dark", lambda: dark)
    info = regexinfo.get_re_info()
    assert f"color-scheme: {'dark' if dark else 'light'}" in info
    assert "$" not in info.split("<tbody>")[0]


def test_info_dialog(frame):
    dlg = regexinfo.InfoDialog(frame)
    evt = FakeEvent(GetKeyCode=ord("a"))
    dlg.keystroke_all(evt)
    assert evt.skipped

    def escape():
        dlg.keystroke_all(FakeEvent(GetKeyCode=wx.WXK_ESCAPE))

    assert modal(dlg, escape) == 0
    escape()
    assert pump(lambda: gone(dlg))


def test_info_button(frame):
    button = regexinfo.InfoButton(frame)
    button.mouse_motion_event(FakeEvent(Moving=True))
    button.mouse_motion_event(FakeEvent(Moving=False))
    button.show_regex_help(FakeEvent())
    dlg = button.dlg
    assert dlg is not None
    assert dlg.IsShown()
    button.show_regex_help(FakeEvent())
    assert button.dlg is dlg
