"""Tests for :mod:`ablib.ui.htmlinfo`."""

import pytest
import wx
from wx import html2 as webview

from ablib.ui import htmlinfo, scaling
from ablib.ui.imglib import _self as imglib
from tests.ui.conftest import FakeEvent, as_event, fake_event, gone, modal, pump


def make_dialog(parent: wx.Window) -> htmlinfo.HtmlInfoDialog:
    page = htmlinfo.get_page("Info", "<p>Text</p>")
    return htmlinfo.HtmlInfoDialog(parent, "Info", page)


@pytest.mark.parametrize("dark", [True, False])
def test_page_follows_the_theme(
    monkeypatch: pytest.MonkeyPatch, wx_app: wx.App, dark: bool
) -> None:
    monkeypatch.setattr(htmlinfo.theme, "is_dark", lambda: dark)
    page = htmlinfo.get_page("Info", "")
    assert f"color-scheme: {'dark' if dark else 'light'}" in page
    assert "$" not in page


def test_page_texts_are_escaped(wx_app: wx.App) -> None:
    page = htmlinfo.get_page("A & B", "<p>$text $$</p>", {"text": "<$x>"})
    assert "<title>A &amp; B</title>" in page
    assert "<p>&lt;$x&gt; $</p>" in page


def test_page_with_a_missing_text(wx_app: wx.App) -> None:
    with pytest.raises(KeyError):
        htmlinfo.get_page("Info", "$text")


def test_missing_html_file() -> None:
    with pytest.raises(FileNotFoundError):
        htmlinfo.read_html("missing")


def test_dialog_closes_with_escape(frame: wx.Frame) -> None:
    dlg = make_dialog(frame)
    evt = FakeEvent(GetKeyCode=ord("a"))
    dlg.keystroke_all(as_event(wx.KeyEvent, evt))
    assert evt.skipped

    def escape() -> None:
        dlg.keystroke_all(fake_event(wx.KeyEvent, GetKeyCode=wx.WXK_ESCAPE))

    assert modal(dlg, escape) == 0
    escape()
    assert pump(lambda: gone(dlg))


@pytest.mark.parametrize(
    ("url", "opened"), [("https://example.org/", True), ("about:blank", False)]
)
def test_only_web_links_open_in_the_browser(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch, url: str, opened: bool
) -> None:
    urls: list[str] = []
    monkeypatch.setattr(wx, "LaunchDefaultBrowser", urls.append)
    dlg = make_dialog(frame)
    event_type = webview.wxEVT_WEBVIEW_NAVIGATING
    evt = webview.WebViewEvent(event_type, dlg.GetId(), url, "")
    dlg.open_link(evt)
    assert urls == ([url] if opened else [])
    assert evt.IsAllowed() != opened
    dlg.Destroy()


def test_button_shows_the_package_icon(frame: wx.Frame) -> None:
    button = htmlinfo.HtmlInfoButton(frame, make_dialog)
    size = frame.FromDIP(scaling.icon_size())
    assert button.GetBitmap().GetSize() == size
    shown = button.GetBitmap().ConvertToImage().GetData()
    icon = imglib.bundle("info").GetBitmap(size)
    assert shown == icon.ConvertToImage().GetData()


def test_button_creates_the_dialog_once(frame: wx.Frame) -> None:
    button = htmlinfo.HtmlInfoButton(frame, make_dialog)
    button.mouse_motion_event(fake_event(wx.MouseEvent, Moving=True))
    button.mouse_motion_event(fake_event(wx.MouseEvent, Moving=False))
    button.show_info(fake_event(wx.MouseEvent))
    dlg = button.dlg
    assert dlg is not None
    assert dlg.IsShown()
    assert button.show_dialog() is dlg


def test_button_in_a_modal_dialog_opens_a_modal_one(
    frame: wx.Frame,
) -> None:
    parent = wx.Dialog(frame)
    button = htmlinfo.HtmlInfoButton(parent, make_dialog)
    states = []

    def close() -> None:
        assert button.dlg is not None
        states.append(button.dlg.IsModal())
        button.dlg.EndModal(0)

    def show() -> None:
        wx.CallLater(200, close)
        button.show_dialog()
        parent.EndModal(0)

    modal(parent, show)
    assert states == [True]
    parent.Destroy()


@pytest.mark.parametrize("title", ["Info", ""])
def test_page_is_hidden_until_it_is_loaded(frame: wx.Frame, title: str) -> None:
    page = htmlinfo.get_page(title, "<p>Text</p>")
    dlg = htmlinfo.HtmlInfoDialog(frame, "Info", page)
    heights: list[int] = []

    def check_hidden() -> None:
        assert not dlg.textview.IsShown()
        heights.append(dlg.textview.GetSize().height)

    def wait() -> None:
        if dlg and dlg.textview.IsShown():
            dlg.EndModal(wx.ID_OK)
        elif dlg:
            wx.CallLater(20, wait)

    # Needs a real event loop: on Windows, it stays hidden with 'pump'
    assert modal(dlg, check_hidden, wait) == wx.ID_OK
    assert heights == [dlg.textview.GetSize().height]
    dlg.Destroy()


def test_dialog_can_be_closed_before_the_page_is_loaded(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(htmlinfo, "SHOW_TIMEOUT", 50)
    dialogs = [make_dialog(frame) for _ in range(5)]
    for dlg in dialogs:
        dlg.Destroy()
    pump(timeout=0.2)
    assert not any(dialogs)
