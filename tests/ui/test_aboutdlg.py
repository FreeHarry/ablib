"""Tests for :mod:`ablib.ui.aboutdlg`."""

import time

import pytest
import wx

from ablib.ui import aboutdlg

PKG_INFO = {
    "title": "Fictional App",
    "description": "An app that exists only in tests. " * 4,
    "version": "1.2.3",
    "build": "86400",
    "author": "Jane Doe",
}


def test_conv_sec_to_time() -> None:
    expected = time.strftime("%Y", time.localtime(86400))
    assert aboutdlg.conv_sec_to_time(86400, "%Y") == expected
    assert aboutdlg.conv_sec_to_time("") == "Unknown"
    assert aboutdlg.conv_sec_to_time("x", default="-") == "-"
    assert aboutdlg.conv_sec_to_time(10**20, default="-") == "-"


def test_braces_in_description(frame: wx.Frame) -> None:
    info = dict(PKG_INFO, description="Shows {title} and {0} and {")
    dlg = aboutdlg.get_dlg(frame, "About", info)
    assert "Shows {title} and {0} and {" in dlg.GetMessage()
    dlg.Destroy()


def test_get_dlg(frame: wx.Frame) -> None:
    dlg = aboutdlg.get_dlg(frame, "About", PKG_INFO)
    msg = dlg.GetMessage()
    assert msg.startswith("Fictional App\n\nAn app")
    assert "Version: 1.2.3" in msg
    assert "Support" not in msg
    assert msg.endswith("{copyright}")
    dlg.Destroy()
    info = dict(PKG_INFO, author_email="jane@example.com", copyright="(c)")
    dlg = aboutdlg.get_dlg(frame, "About", info)
    assert "Support: jane@example.com\n\n(c)" in dlg.GetMessage()
    dlg.Destroy()


def test_show(frame: wx.Frame, monkeypatch: pytest.MonkeyPatch) -> None:
    shown = []
    monkeypatch.setattr(
        wx.MessageDialog, "ShowModal", lambda dlg: shown.append(dlg)
    )
    aboutdlg.show(frame, "About", PKG_INFO)
    assert len(shown) == 1
