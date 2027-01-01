"""Scrolled message dialog with the views TEXT, STC, HTML and WEBVIEW."""

import os
import sys
from pathlib import Path
from typing import Any

import wx
import wx.html
from wx import html2 as webview
from wx import stc as stc

from ablib import ospath
from ablib.etc import StrPath, _  # init gettext translation
from ablib.ui import clipboard, return_code, scaling, theme, top_window
from ablib.ui.imglib import _self as imglib

if sys.platform == "win32":
    import win32gui

# Message of the Windows rich edit control; wx has no name for it
EM_SETTARGETDEVICE = 0x0448

# ============================================================================ #


def set_clipbrd_text(text: str) -> None:
    """Set the text to the clipboard."""
    clipboard.set_text(text)


# ============================================================================ #


class HtmlWindow(wx.html.HtmlWindow):
    """Window for simple HTML text."""

    def __init__(self, parent: wx.Window) -> None:
        super().__init__(parent, -1)
        self.SetBorders(5)
        self.Bind(wx.EVT_KEY_DOWN, self.key_stroke)
        self.Bind(wx.html.EVT_HTML_LINK_CLICKED, self.html_link_clicked)
        self.Bind(wx.EVT_SCROLLWIN, self.win_scroll)

    def key_stroke(self, evt: wx.KeyEvent) -> None:
        """Copy the selected text with Ctrl+C."""
        key = evt.GetKeyCode()
        if evt.ControlDown() and key == ord("C"):
            text = self.SelectionToText()
            set_clipbrd_text(text)
        evt.Skip()

    def html_link_clicked(self, evt: wx.html.HtmlLinkEvent) -> None:
        """Open the link in the web browser."""
        url = evt.GetLinkInfo().GetHref()
        ospath.open_default_webbrowser(url)

    def win_scroll(self, evt: wx.ScrollWinEvent) -> None:
        """Redraw all, so no copies of the focus frame are scrolled."""
        evt.Skip()
        if self.HasFocus():
            wx.CallAfter(lambda: self and self.Refresh())


class StcTextCtrl(stc.StyledTextCtrl):
    """Text control for code."""

    def __init__(
        self,
        parent: wx.Window,
        size: wx.Size | tuple[int, int] = wx.DefaultSize,
    ) -> None:
        super().__init__(parent, size=size, style=0)
        self.SetMarginWidth(1, 0)  # switch off margin typ 1
        theme.set_stc_colors(self)

    def set_lex_config(self) -> None:
        """Highlight the syntax of option files."""
        self.SetLexer(stc.STC_LEX_PROPERTIES)
        styles = {
            stc.STC_PROPS_DEFAULT: "fore:#000000",
            stc.STC_PROPS_COMMENT: "fore:#008000",
            stc.STC_PROPS_SECTION: "bold,fore:#0000FF",
            stc.STC_PROPS_ASSIGNMENT: "fore:#FF0000",
            stc.STC_PROPS_DEFVAL: "fore:#8000FF",
            stc.STC_PROPS_KEY: "fore:#804000",
        }
        theme.set_stc_colors(self, styles)


class ScrolledMessageDialog(wx.Dialog):
    """Scrolled message dialog."""

    def __init__(
        self,
        parent: wx.Window | None,
        title: str,
        message: str = "",
        msgmode: str = "TEXT",
        readonly: bool = True,
        pos: wx.Point | tuple[int, int] = wx.DefaultPosition,
        size: wx.Size | tuple[int, int] | None = None,
        style: int = wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
    ) -> None:
        """Create the dialog.

        :param parent: Parent window.
        :param title: Dialog title.
        :param message: Text shown in the text box.
        :param msgmode: Message view mode (TEXT, STC, HTML, WEBVIEW).
        :param readonly: Make the text read-only.
        :param pos: Position of the dialog.
        :param size: Size of the dialog; `None` uses a default size.
        :param style: Window style flags.
        :raises Exception: If ``msgmode`` isn't supported.
        """
        super().__init__(parent, -1, title, pos, style=style)
        self.SetSize(size or scaling.dlu(self, (250, 125)))
        self.SetIcon(top_window().GetIcon())

        #
        self.parent = parent
        self.message = message
        self.msgmode = msgmode.upper()
        self.readonly = readonly

        self.font: wx.Font | None = None
        self.view_pos = 0  # 0=top, 1=bottom
        self.msg_storage: StrPath | None = None

        x, y = pos
        if x == -1 and y == -1:
            self.CenterOnScreen(wx.BOTH)

        # Its type depends on msgmode; each use checks msgmode first
        self.textview: Any
        if self.msgmode == "TEXT":
            style = wx.TE_MULTILINE | wx.TE_RICH | wx.HSCROLL
            if self.readonly:
                style = style | wx.TE_READONLY
            self.textview = wx.TextCtrl(self, -1, message, style=style)
        elif self.msgmode == "STC":
            self.textview = StcTextCtrl(self)
            self.set_message(message)
            self.textview.SetReadOnly(self.readonly)
        elif self.msgmode == "HTML":
            self.textview = HtmlWindow(self)
            self.textview.SetPage(message)
        elif self.msgmode == "WEBVIEW":
            if sys.platform == "linux":
                # Workaround for webkit backend with NVIDIA card on linux.
                # See https://github.com/tauri-apps/wry/issues/1366
                os.environ["WEBKIT_DISABLE_DMABUF_RENDERER"] = "1"
            self.textview = webview.WebView.New(self)
            self.textview.SetPage(message, "")
        else:
            raise Exception(f"message mode '{self.msgmode}' not supported")

        # Buttons
        self.toggle_view_pos_btn = wx.Button(self, -1, style=wx.BU_EXACTFIT)
        self.toggle_view_pos_btn.SetBitmap(imglib.bundle("goto-top-bottom"))
        self.toggle_view_pos_btn.SetToolTip(_("Go to page top/bottom"))

        self.wrap_btn = wx.ToggleButton(self, -1, style=wx.BU_EXACTFIT)
        self.wrap_btn.SetBitmap(imglib.bundle("word-wrap"))
        self.wrap_btn.SetToolTip(_("Word wrap lines"))
        self.show_wrap_button()

        self.extrabut = wx.Button(self, wx.ID_MORE, _("Extra"))
        self.savebut = wx.Button(self, wx.ID_SAVE, _("Save"))
        self.okbut = wx.Button(self, wx.ID_OK, _("Ok"))

        # As high as the text buttons and square
        height = self.okbut.GetBestSize().height
        self.toggle_view_pos_btn.SetMinSize(wx.Size(height, height))
        self.wrap_btn.SetMinSize(wx.Size(height, height))
        self.cancelbut = wx.Button(self, wx.ID_CANCEL, _("Cancel"))
        self.extrabut.Show(False)
        self.savebut.Show(False)
        self.cancelbut.Show(False)

        # Events
        self.Bind(wx.EVT_CLOSE, self.close_window)
        self.Bind(wx.EVT_INIT_DIALOG, self.init_dialog)
        self.Bind(wx.EVT_BUTTON, self.toggle_view_pos, self.toggle_view_pos_btn)
        self.Bind(wx.EVT_TOGGLEBUTTON, self.toggle_line_wrapping, self.wrap_btn)
        self.Bind(wx.EVT_BUTTON, self.extra, self.extrabut)
        self.Bind(wx.EVT_BUTTON, self.save, self.savebut)
        self.Bind(wx.EVT_BUTTON, self.commit, self.okbut)
        self.Bind(wx.EVT_BUTTON, self.close_window, self.cancelbut)

        # Sizing
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.toggle_view_pos_btn, 0, wx.EXPAND)
        sizer.Add(self.wrap_btn, 0, wx.EXPAND | wx.LEFT, 5)
        sizer.Add(wx.Size(), 1, wx.EXPAND | wx.ALL, 0)
        sizer.Add(self.extrabut, 0, wx.EXPAND | wx.LEFT, 5)
        sizer.Add(self.savebut, 0, wx.EXPAND | wx.LEFT, 5)
        sizer.Add(self.okbut, 0, wx.EXPAND | wx.LEFT, 5)
        sizer.Add(self.cancelbut, 0, wx.EXPAND | wx.LEFT, 5)

        sizer2 = wx.BoxSizer(wx.VERTICAL)
        sizer2.Add(self.textview, 1, wx.EXPAND | wx.RIGHT | wx.LEFT | wx.TOP, 5)
        sizer2.Add(sizer, 0, wx.EXPAND | wx.ALL, 5)

        self.SetAutoLayout(True)
        self.SetSizer(sizer2)
        self.Layout()

        # The html view draws a focus frame, so the focus starts at the button
        self.okbut.SetFocus()

    def __can_wrap(self) -> bool:
        """Return `True` if the line wrapping of the view can be changed."""
        return self.msgmode in ("TEXT", "STC")

    def __run_script(self, script: str) -> None:
        """Run the JavaScript in the web view."""
        if sys.platform == "win32":
            # RunScript waits in its own event loop, which blocks the modal one
            self.textview.RunScriptAsync(script)
        else:
            # RunScriptAsync crashes on GTK if the view is destroyed meanwhile
            self.textview.RunScript(script)

    # ========== #

    def init_dialog(self, evt: wx.InitDialogEvent) -> None:
        """Fit the dialog to an HTML page when it is shown."""
        evt.Skip()
        if self.msgmode == "HTML":
            wx.CallAfter(self.fit_to_html_page)  # after the first layout

    # ========== #

    def get_view_ctrl(self) -> wx.Window:
        """Return the view control."""
        return self.textview

    def get_best_width_to_text(
        self, minwidth: int = 100, maxwidth: int = 1000
    ) -> int:
        """Return the best width of the view for the text, within the limits."""
        if self.msgmode not in ("HTML", "WEBVIEW"):
            width = 0
            if self.message:
                width = max(
                    [
                        self.textview.GetFullTextExtent(line, self.font)[0]
                        for line in self.message.splitlines()
                    ]
                )
            diff = self.GetSize() - self.textview.GetSize()
            diff2 = self.textview.GetSize() - self.textview.GetClientSize()
            return min(max(minwidth, width), maxwidth) + diff[0] + diff2[0]
        return self.textview.GetSize()[0]

    def set_best_size_to_text(
        self,
        minwidth: int = 100,
        maxwidth: int = 1000,
        height: int | None = None,
    ) -> None:
        """Set the best size of the view for the text, within the limits."""
        width = self.get_best_width_to_text(minwidth, maxwidth)
        if height is None:
            height = int(width * 0.66)
        self.textview.SetMinSize((width, height))
        self.Fit()

    def fit_to_html_page(self, max_part: float = 2 / 3) -> None:
        """Enlarge the dialog so the HTML page fits without scrolling.

        ``max_part`` is the maximal part of the screen size.
        """
        cell = self.textview.GetInternalRepresentation()
        if not cell:
            return
        client = self.textview.GetClientSize()
        missing = wx.Size(
            max(0, cell.GetWidth() - client.width),
            max(0, cell.GetHeight() - client.height),
        )
        if missing == wx.Size(0, 0):
            return
        display = wx.Display.GetFromWindow(self)
        area = wx.Display(max(display, 0)).GetClientArea()
        size = self.GetSize()
        size += missing
        size.DecTo(
            wx.Size(int(area.width * max_part), int(area.height * max_part))
        )
        self.SetSize(size)
        self.Layout()
        self.textview.Layout()  # wraps the page to the new width

    def set_font(self, font: wx.Font) -> None:
        """Set the font of the message."""
        self.font = font
        if self.msgmode == "TEXT":
            self.textview.SetFont(font)
        elif self.msgmode == "STC":
            # The lexer styles and the default style for any other text
            for style in range(stc.STC_STYLE_DEFAULT + 1):
                self.textview.StyleSetFont(style, font)
        elif self.msgmode == "HTML":
            self.textview.SetStandardFonts(
                font.GetPointSize(), font.GetFaceName()
            )
        elif self.msgmode == "WEBVIEW":
            pass  # font can't be set directly
        self.Update()

    def toggle_view_pos(self, evt: wx.CommandEvent) -> None:
        """Go to the top or the bottom of the page in turn."""
        if self.view_pos:
            self.goto_top()
        else:
            self.goto_bottom()

    def goto_top(self) -> None:
        """Go to the top of the page."""
        if self.msgmode == "TEXT":
            self.textview.SetInsertionPoint(0)
        elif self.msgmode == "STC":
            self.textview.DocumentStart()
        elif self.msgmode == "HTML":
            self.textview.Freeze()
            self.textview.ScrollPages(-sys.maxsize)
            self.textview.Thaw()
        elif self.msgmode == "WEBVIEW":
            self.__run_script("scrollTo(0, 0)")
        self.view_pos = 0
        if self.msgmode != "HTML":
            self.textview.SetFocus()

    def goto_bottom(self) -> None:
        """Go to the bottom of the page."""
        if self.msgmode == "TEXT":
            self.textview.SetInsertionPointEnd()
        elif self.msgmode == "STC":
            self.textview.DocumentEnd()
        elif self.msgmode == "HTML":
            self.textview.Freeze()
            self.textview.ScrollPages(sys.maxsize)
            self.textview.Thaw()
        elif self.msgmode == "WEBVIEW":
            self.__run_script(
                "scrollTo(0, document.body.scrollHeight||"
                "document.documentElement.scrollHeight)"
            )
        self.view_pos = 1
        if self.msgmode != "HTML":
            self.textview.SetFocus()

    def toggle_line_wrapping(self, evt: wx.CommandEvent) -> None:
        """Wrap long lines or not, as the button is pressed."""
        self.set_line_wrapping(evt.IsChecked())

    def set_line_wrapping(self, state: bool = True) -> None:
        """Wrap long lines or not; HTML pages always wrap."""
        if not self.__can_wrap():
            return
        self.wrap_btn.SetValue(state)
        if self.msgmode == "STC":
            self.textview.SetWrapMode(
                stc.STC_WRAP_WORD if state else stc.STC_WRAP_NONE
            )
        elif sys.platform == "win32":
            # wx can't change the style of an existing control here
            win32gui.SendMessage(
                self.textview.GetHandle(), EM_SETTARGETDEVICE, 0, int(not state)
            )
        else:
            style = self.textview.GetWindowStyleFlag() & ~wx.HSCROLL
            self.textview.SetWindowStyleFlag(
                style if state else style | wx.HSCROLL
            )

    def show_wrap_button(self, state: bool = True) -> None:
        """Show or hide the button to wrap lines; HTML pages never show it."""
        self.wrap_btn.Show(state and self.__can_wrap())
        self.Update()

    def show_view_pos_button(self, state: bool = True) -> None:
        """Show or hide the button to go to the top or bottom."""
        self.toggle_view_pos_btn.Show(state)
        self.Update()

    def show_extra_button(self, state: bool = True) -> None:
        """Show or hide the extra button."""
        self.extrabut.Show(state)
        self.Update()

    def show_save_button(self, state: bool = True) -> None:
        """Show or hide the save button."""
        self.savebut.Show(state)
        self.Update()

    def show_cancel_button(self, state: bool = True) -> None:
        """Show or hide the cancel button."""
        self.cancelbut.Show(state)
        self.Update()

    def show_ok_button(self, state: bool = True) -> None:
        """Show or hide the Ok button."""
        self.okbut.Show(state)
        self.Update()

    def show_all_buttons(self, state: bool = True) -> None:
        """Show or hide all buttons."""
        for btn in (
            self.show_view_pos_button,
            self.show_wrap_button,
            self.show_extra_button,
            self.show_save_button,
            self.show_cancel_button,
            self.show_ok_button,
        ):
            btn(state)

    def set_extra_button_text(self, text: str) -> None:
        """Set the text of the extra button."""
        self.extrabut.SetLabel(text)
        self.Update()

    def set_save_button_text(self, text: str) -> None:
        """Set the text of the save button."""
        self.savebut.SetLabel(text)
        self.Update()

    def set_cancel_button_text(self, text: str) -> None:
        """Set the text of the cancel button."""
        self.cancelbut.SetLabel(text)
        self.Update()

    def set_ok_button_text(self, text: str) -> None:
        """Set the text of the Ok button."""
        self.okbut.SetLabel(text)
        self.Update()

    def set_message_storage(self, path: StrPath | None) -> None:
        """Set the default path of the save button."""
        self.msg_storage = path

    def set_message(self, message: str = "") -> None:
        """Set a new message."""
        self.message = message
        if self.msgmode == "TEXT":
            self.textview.SetValue(message)
        elif self.msgmode == "STC":
            # A read-only control ignores changes by the program, too
            readonly = self.textview.GetReadOnly()
            self.textview.SetReadOnly(False)
            self.textview.SetText(message)
            self.textview.SetReadOnly(readonly)
        elif self.msgmode == "HTML":
            self.textview.SetPage(message)
        elif self.msgmode == "WEBVIEW":
            self.textview.SetPage(message, "")
        self.Update()

    def append_message(self, append_message: str = "") -> None:
        """Append the text to the message."""
        self.message += append_message
        if self.msgmode == "TEXT":
            self.textview.AppendText(append_message)
            self.textview.ShowPosition(self.textview.GetLastPosition())
        elif self.msgmode == "STC":
            readonly = self.textview.GetReadOnly()
            self.textview.SetReadOnly(False)
            self.textview.AppendText(append_message)
            self.textview.SetReadOnly(readonly)
            self.textview.DocumentEnd()
            self.textview.EnsureCaretVisible()
        elif self.msgmode == "HTML":
            self.textview.SetPage(self.message)
        elif self.msgmode == "WEBVIEW":
            self.textview.SetPage(self.message, "")
        self.Update()

    def get_message(self) -> str:
        """Return the message as it was set."""
        return self.message

    def get_modified_message(self) -> str:
        """Return the message with the changes of the user."""
        if self.msgmode == "TEXT":
            return self.textview.GetValue()
        elif self.msgmode == "STC":
            return self.textview.GetText()
        # HTML or WEBVIEW; __init__ rejects other modes
        return self.message

    def extra(self, evt: wx.CommandEvent) -> None:
        """Handle the extra button."""
        self.close_window(evt)

    def save(self, evt: wx.CommandEvent) -> None:
        """Save the message to a file chosen by the user."""
        ext = ".txt" if self.msgmode in ("TEXT", "STC") else ".html"

        if self.msg_storage:
            storage = Path(self.msg_storage)
            dname, name = str(storage.parent), storage.name
        else:
            dname, name = str(Path.home()), "message" + ext

        with wx.FileDialog(
            self,
            _("Save text"),
            dname,
            name,
            wildcard=_("All files") + "|*",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as fdlg:
            if fdlg.ShowModal() != wx.ID_OK:
                return
            path = Path(fdlg.GetPath())
        try:
            path.write_text(self.get_modified_message(), encoding="utf-8")
        except OSError as err:
            wx.MessageBox(str(err), _("Error"), wx.OK | wx.ICON_ERROR, self)

    def commit(self, evt: wx.CommandEvent) -> None:
        """Close the dialog with the Ok button."""
        self.close_window(evt)

    def close_window(self, evt: wx.Event) -> None:
        """Close the dialog."""
        if self.IsModal():
            self.EndModal(return_code(evt))
        else:
            self.SetReturnCode(return_code(evt))
            self.Destroy()
