"""Tests for :mod:`ablib.ui.scrollmsgdialog`."""

import os
import sys
from pathlib import Path
from typing import Self

import pytest
import wx
from wx import stc

from ablib.ui import scrollmsgdialog
from tests.ui.conftest import FakeEvent, click, fake_event, gone, modal, pump

MODES = ["TEXT", "STC", "HTML", "WEBVIEW"]
MESSAGE = "First line\nA much longer second line\n"


def make(
    frame: wx.Frame,
    mode: str,
    readonly: bool = True,
    pos: wx.Point = wx.DefaultPosition,
) -> scrollmsgdialog.ScrolledMessageDialog:
    return scrollmsgdialog.ScrolledMessageDialog(
        frame, "Title", MESSAGE, msgmode=mode, readonly=readonly, pos=pos
    )


@pytest.mark.parametrize("mode", MODES)
def test_messages(frame: wx.Frame, mode: str) -> None:
    dlg = make(frame, mode.lower())
    assert dlg.get_view_ctrl() is dlg.textview
    dlg.append_message("Appended")
    assert dlg.get_message() == MESSAGE + "Appended"
    dlg.set_message("New")
    assert dlg.get_message() == "New"
    assert dlg.get_modified_message() == "New"


def test_stc_stays_readonly(frame: wx.Frame) -> None:
    dlg = make(frame, "STC")
    dlg.append_message("Appended")
    assert dlg.get_modified_message() == MESSAGE + "Appended"
    assert dlg.textview.GetReadOnly()


def test_editable_stc(frame: wx.Frame) -> None:
    dlg = make(frame, "STC", readonly=False)
    dlg.append_message("Appended")
    assert dlg.get_modified_message() == MESSAGE + "Appended"
    dlg.set_message("New")
    assert dlg.get_modified_message() == "New"


@pytest.mark.parametrize("mode", MODES)
def test_view_and_font(frame: wx.Frame, mode: str) -> None:
    dlg = make(frame, mode)
    dlg.set_font(wx.Font(wx.FontInfo(10).Family(wx.FONTFAMILY_TELETYPE)))
    click(dlg.toggle_view_pos_btn)
    assert dlg.view_pos == 1
    click(dlg.toggle_view_pos_btn)
    assert dlg.view_pos == 0
    assert dlg.get_best_width_to_text() > 0
    dlg.set_best_size_to_text()
    dlg.set_best_size_to_text(height=50)


def test_stc_font_reaches_all_styles(frame: wx.Frame) -> None:
    dlg = make(frame, "STC")
    dlg.set_font(wx.Font(wx.FontInfo(17).Family(wx.FONTFAMILY_TELETYPE)))
    for style in (stc.STC_PROPS_KEY, stc.STC_STYLE_DEFAULT):
        assert dlg.textview.StyleGetSize(style) == 17


@pytest.mark.parametrize("readonly", [True, False])
def test_wrap_button_in_text_view(frame: wx.Frame, readonly: bool) -> None:
    dlg = make(frame, "TEXT", readonly=readonly)
    text = "word " * 300
    dlg.set_message(text)
    dlg.Show()

    def last_row_is_below() -> bool:
        return dlg.textview.PositionToCoords(len(text) - 1).y > 50

    assert dlg.wrap_btn.IsShown()
    assert not dlg.wrap_btn.GetValue()
    assert not pump(last_row_is_below, 0.3)
    click(dlg.wrap_btn, wx.wxEVT_TOGGLEBUTTON, 1)
    assert pump(last_row_is_below)
    assert dlg.get_modified_message() == text
    click(dlg.wrap_btn, wx.wxEVT_TOGGLEBUTTON, 0)
    assert pump(lambda: not last_row_is_below())


def test_wrap_button_in_stc_view(frame: wx.Frame) -> None:
    dlg = make(frame, "STC")
    assert dlg.textview.GetWrapMode() == stc.STC_WRAP_NONE
    click(dlg.wrap_btn, wx.wxEVT_TOGGLEBUTTON, 1)
    assert dlg.textview.GetWrapMode() == stc.STC_WRAP_WORD
    dlg.set_line_wrapping(False)
    assert dlg.textview.GetWrapMode() == stc.STC_WRAP_NONE
    assert not dlg.wrap_btn.GetValue()


@pytest.mark.parametrize("mode", ["HTML", "WEBVIEW"])
def test_no_wrap_button_for_pages(frame: wx.Frame, mode: str) -> None:
    dlg = make(frame, mode)
    dlg.show_all_buttons()
    dlg.set_line_wrapping()
    assert not dlg.wrap_btn.IsShown()
    assert not dlg.wrap_btn.GetValue()


def test_empty_text_width(frame: wx.Frame) -> None:
    dlg = scrollmsgdialog.ScrolledMessageDialog(frame, "Title")
    assert dlg.get_best_width_to_text(minwidth=120) >= 120


def test_editable_text(frame: wx.Frame) -> None:
    dlg = make(frame, "TEXT", readonly=False, pos=wx.Point(5, 5))
    dlg.textview.SetValue("edited")
    assert dlg.get_modified_message() == "edited"
    assert dlg.get_message() == MESSAGE


def test_unknown_mode(frame: wx.Frame) -> None:
    with pytest.raises(Exception, match="'PDF' not supported"):
        make(frame, "pdf")


def test_buttons(frame: wx.Frame) -> None:
    dlg = make(frame, "TEXT")
    dlg.show_all_buttons()
    assert dlg.extrabut.IsShown()
    assert dlg.cancelbut.IsShown()
    for name, setter in [
        ("extrabut", dlg.set_extra_button_text),
        ("savebut", dlg.set_save_button_text),
        ("cancelbut", dlg.set_cancel_button_text),
        ("okbut", dlg.set_ok_button_text),
    ]:
        setter(name)
        assert getattr(dlg, name).GetLabel() == name
    dlg.show_all_buttons(False)
    assert not dlg.okbut.IsShown()


@pytest.mark.parametrize("button", ["extrabut", "okbut", "cancelbut"])
def test_modal_results(frame: wx.Frame, button: str) -> None:
    dlg = make(frame, "TEXT")
    btn = getattr(dlg, button)
    assert modal(dlg, lambda: click(btn)) == btn.GetId()


def test_close_without_modal(frame: wx.Frame) -> None:
    dlg = make(frame, "TEXT")
    click(dlg.okbut)
    assert pump(lambda: gone(dlg))


@pytest.mark.parametrize(
    ("mode", "storage", "name"),
    [("TEXT", None, "message.txt"), ("HTML", "dir/page.htm", "page.htm")],
)
def test_save(
    frame: wx.Frame,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    storage: str | None,
    name: str,
) -> None:
    dlg = make(frame, mode)
    if storage:
        dlg.set_message_storage(str(tmp_path / storage))
    asked = []

    class FakeFileDialog:
        def __init__(
            self,
            parent: wx.Window,
            title: str,
            dname: str,
            fname: str,
            **kwargs: object,
        ) -> None:
            asked.append(fname)

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def ShowModal(self) -> int:  # noqa: N802 - mirrors the wx API
            return wx.ID_OK if len(asked) == 1 else wx.ID_CANCEL

        def GetPath(self) -> str:  # noqa: N802 - mirrors the wx API
            return str(tmp_path / "saved")

    monkeypatch.setattr(wx, "FileDialog", FakeFileDialog)
    click(dlg.savebut)
    click(dlg.savebut)
    assert asked == [name, name]
    assert (tmp_path / "saved").read_text(encoding="utf-8") == MESSAGE

    # A failure is shown
    (tmp_path / "saved").unlink()
    (tmp_path / "saved").mkdir()
    errors = []
    monkeypatch.setattr(wx, "MessageBox", lambda msg, *a: errors.append(msg))
    asked.clear()
    click(dlg.savebut)
    assert "saved" in errors[0]


def test_html_window(frame: wx.Frame, monkeypatch: pytest.MonkeyPatch) -> None:
    dlg = make(frame, "HTML")
    html = dlg.textview
    copied, opened = [], []
    monkeypatch.setattr(scrollmsgdialog, "set_clipbrd_text", copied.append)
    monkeypatch.setattr(
        scrollmsgdialog.ospath, "open_default_webbrowser", opened.append
    )
    html.key_stroke(FakeEvent(GetKeyCode=ord("C"), ControlDown=True))
    html.key_stroke(FakeEvent(GetKeyCode=ord("V"), ControlDown=True))
    assert copied == [""]
    link = FakeEvent(GetHref="https://example.com")
    html.html_link_clicked(FakeEvent(GetLinkInfo=link))
    assert opened == ["https://example.com"]
    monkeypatch.setattr(html, "HasFocus", lambda: True)
    html.win_scroll(FakeEvent())
    pump(timeout=0.1)


def test_html_fits_page(frame: wx.Frame) -> None:
    page = "<p>" + "word " * 500 + "</p>"
    dlg = scrollmsgdialog.ScrolledMessageDialog(
        frame, "Title", page, msgmode="HTML", size=wx.Size(200, 100)
    )
    dlg.init_dialog(fake_event(wx.InitDialogEvent))
    pump(timeout=0.1)
    size = dlg.GetSize()
    dlg.fit_to_html_page()
    assert dlg.GetSize() == size
    dlg.textview.SetPage("")
    dlg.fit_to_html_page()
    dlg.textview.GetInternalRepresentation = lambda: None
    dlg.fit_to_html_page()


def test_clipboard_text(monkeypatch: pytest.MonkeyPatch) -> None:
    texts = []
    monkeypatch.setattr(scrollmsgdialog.clipboard, "set_text", texts.append)
    scrollmsgdialog.set_clipbrd_text("abc")
    assert texts == ["abc"]


def test_stc_has_system_colours(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    colour = wx.Colour(1, 2, 3)
    monkeypatch.setattr(wx.SystemSettings, "GetColour", lambda index: colour)
    dlg = make(frame, "STC")
    for style in (0, stc.STC_STYLE_DEFAULT):
        assert dlg.textview.StyleGetBackground(style) == colour
        assert dlg.textview.StyleGetForeground(style) == colour


def test_stc_lexer(frame: wx.Frame) -> None:
    ctrl = scrollmsgdialog.StcTextCtrl(frame)
    ctrl.set_lex_config()
    assert ctrl.GetLexer() == stc.STC_LEX_PROPERTIES


def test_webview_workaround(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("WEBKIT_DISABLE_DMABUF_RENDERER", raising=False)
    make(frame, "WEBVIEW")
    assert os.environ["WEBKIT_DISABLE_DMABUF_RENDERER"] == "1"
