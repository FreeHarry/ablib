# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Shows messages in a srolled message dialog. Currently there are four types
of text views possible: TEXT, STC, HTML, WEBVIEW
"""

import os
import sys

import wx
import wx.html
from wx import html2 as webview
from wx import stc as stc

from ablib import ospath
from ablib.etc import _  # init gettext translation
from ablib.ui import scaling

# Replacements of the syntax colors for dark themes
STC_COLORS_DARK = {
    "#000000": "#E0E0E0",
    "#008000": "#7DC97D",
    "#0000FF": "#82AAFF",
    "#FF0000": "#FF7373",
    "#8000FF": "#C49BFF",
    "#804000": "#D6A57A",
    "#FF8000": "#FFB066",
    "#FEFDE0": "#3A3920",
}


def set_clipbrd_text(text):
    """Set text to clipboard"""
    data = wx.TextDataObject(text)
    try:
        clipboard = wx.TheClipboard
        clipboard.Open()
        clipboard.SetData(data)
        clipboard.Flush()
    except Exception:
        pass
    finally:
        clipboard.Close()


def set_stc_styles(ctrl, styles):
    """
    Set the styles of a wx.stc.StyledTextCtrl suitable to the system theme.
    ctrl = the StyledTextCtrl
    styles = a dict like {style number: style spec}, defined for a light theme
    """
    bg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
    fg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
    ctrl.StyleSetBackground(stc.STC_STYLE_DEFAULT, bg)
    ctrl.StyleSetForeground(stc.STC_STYLE_DEFAULT, fg)
    ctrl.StyleClearAll()
    ctrl.SetCaretForeground(fg)
    is_dark = wx.SystemSettings.GetAppearance().IsDark()
    for number, spec in styles.items():
        if is_dark:
            for light, dark in STC_COLORS_DARK.items():
                spec = spec.replace(light, dark)
        ctrl.StyleSetSpec(number, spec)


# ============================================================================ #


class HtmlWindow(wx.html.HtmlWindow):
    def __init__(self, parent):
        """
        HTML window for showing simple html text
        parent = parent window
        """
        super().__init__(parent, -1)
        self.SetBorders(5)
        self.Bind(wx.EVT_KEY_DOWN, self.key_stroke)
        self.Bind(wx.html.EVT_HTML_LINK_CLICKED, self.html_link_clicked)
        self.Bind(wx.EVT_SCROLLWIN, self.win_scroll)

    def key_stroke(self, evt):
        key = evt.GetKeyCode()
        if evt.ControlDown():
            if key == ord("C"):
                text = self.SelectionToText()
                set_clipbrd_text(text)
        evt.Skip()

    def html_link_clicked(self, evt):
        """Open an url in current browser"""
        url = evt.GetLinkInfo().GetHref()
        ospath.open_default_webbrowser(url)

    def win_scroll(self, evt):
        """Redraw all; else copies of the focus frame are scrolled along"""
        evt.Skip()
        if self.HasFocus():
            wx.CallAfter(lambda: self and self.Refresh())


class StcTextCtrl(stc.StyledTextCtrl):
    def __init__(self, parent, size=wx.DefaultSize):
        """
        StyledTextCtrl window for showing code text.
        parent = parent window
        size = size for the dialog
        """
        super().__init__(parent, size=size, style=0)
        self.SetMarginWidth(1, 0)  # switch off margin typ 1

    def set_lex_config(self):
        self.SetLexer(stc.STC_LEX_PROPERTIES)
        styles = {
            stc.STC_PROPS_DEFAULT: "fore:#000000",
            stc.STC_PROPS_COMMENT: "fore:#008000",
            stc.STC_PROPS_SECTION: "bold,fore:#0000FF",
            stc.STC_PROPS_ASSIGNMENT: "fore:#FF0000",
            stc.STC_PROPS_DEFVAL: "fore:#8000FF",
            stc.STC_PROPS_KEY: "fore:#804000",
        }
        set_stc_styles(self, styles)


class ScrolledMessageDialog(wx.Dialog):
    def __init__(
        self,
        parent,
        title,
        message="",
        msgmode="TEXT",
        readonly=True,
        pos=wx.DefaultPosition,
        size=None,
        style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
    ):
        """
        Shows an scrolled message dialog.
        parent = parent window
        title = dialog title
        message = text to show on the textbox
        msgmode = the message view mode (TEXT, STC, HTML, WEBVIEW)
        readonly = True or False; default is True
        pos = position for the dialog
        size = size for the dialog; a default size is used if size is None
        style = window styling flags
        """

        super().__init__(parent, -1, title, pos, style=style)
        self.SetSize(size or scaling.dlu(self, (250, 125)))
        self.SetIcon(wx.GetApp().GetTopWindow().GetIcon())

        #
        self.parent = parent
        self.message = message
        self.msgmode = msgmode.upper()
        self.readonly = readonly

        self.font = None
        self.view_pos = 0  # 0=top, 1=bottom
        self.msg_storage = None

        x, y = pos
        if x == -1 and y == -1:
            self.CenterOnScreen(wx.BOTH)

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
            raise Exception(
                "message mode '{}' not supported".format(self.msgmode)
            )

        # Buttons
        self.toggle_view_pos_btn = wx.Button(
            self, -1, "⇅", style=wx.BU_EXACTFIT
        )
        self.toggle_view_pos_btn.SetToolTip(_("Go to page top/bottom"))

        self.extrabut = wx.Button(self, wx.ID_MORE, _("Extra"))
        self.savebut = wx.Button(self, wx.ID_SAVE, _("Save"))
        self.okbut = wx.Button(self, wx.ID_OK, _("Ok"))
        self.cancelbut = wx.Button(self, wx.ID_CANCEL, _("Cancel"))
        self.extrabut.Show(False)
        self.savebut.Show(False)
        self.cancelbut.Show(False)

        # Events
        self.Bind(wx.EVT_CLOSE, self.close_window)
        self.Bind(wx.EVT_INIT_DIALOG, self.init_dialog)
        self.Bind(wx.EVT_BUTTON, self.toggle_view_pos, self.toggle_view_pos_btn)
        self.Bind(wx.EVT_BUTTON, self.extra, self.extrabut)
        self.Bind(wx.EVT_BUTTON, self.save, self.savebut)
        self.Bind(wx.EVT_BUTTON, self.commit, self.okbut)
        self.Bind(wx.EVT_BUTTON, self.close_window, self.cancelbut)

        # Sizing
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.toggle_view_pos_btn, 0, wx.ALL, 0)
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

    # ========== #

    def init_dialog(self, evt):
        evt.Skip()
        if self.msgmode == "HTML":
            wx.CallAfter(self.fit_to_html_page)  # after the first layout

    # ========== #

    def get_view_ctrl(self):
        """Returns the view control"""
        return self.textview

    def get_best_width_to_text(self, minwidth=100, maxwidth=1000):
        """Get the best ctrl width of the view in releation to the text"""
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

    def set_best_size_to_text(self, minwidth=100, maxwidth=1000, height=None):
        """Set the best ctrl size of the view in releation to the text"""
        width = self.get_best_width_to_text(minwidth, maxwidth)
        if height is None:
            height = int(width * 0.66)
        self.textview.SetMinSize((width, height))
        self.Fit()

    def fit_to_html_page(self, max_part=2 / 3):
        """
        Enlarge the dialog, so the html page fits without scrolling.
        max_part = the maximal part of the screen size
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
        size = self.GetSize() + missing
        size.DecTo(
            wx.Size(int(area.width * max_part), int(area.height * max_part))
        )
        self.SetSize(size)
        self.Layout()
        self.textview.Layout()  # wraps the page to the new width

    def set_font(self, font):
        """Set message box font"""
        self.font = font
        if self.msgmode == "TEXT":
            self.textview.SetFont(font)
        elif self.msgmode == "STC":
            for style in range(self.textview.GetStyleBitsNeeded()):
                self.textview.StyleSetFont(style, font)
        elif self.msgmode == "HTML":
            self.textview.SetStandardFonts(
                font.GetPointSize(), font.GetFaceName()
            )
        elif self.msgmode == "WEBVIEW":
            pass  # font can't be set directly
        self.Update()

    def toggle_view_pos(self, evt):
        """Toggle the view pos to top or bottom of the page"""
        if self.view_pos:
            self.goto_top()
        else:
            self.goto_bottom()

    def goto_top(self):
        """Go to the top of the page"""
        if self.msgmode == "TEXT":
            self.textview.SetInsertionPoint(0)
        elif self.msgmode == "STC":
            self.textview.DocumentStart()
        elif self.msgmode == "HTML":
            self.textview.Freeze()
            self.textview.ScrollPages(-sys.maxsize)
            self.textview.Thaw()
        elif self.msgmode == "WEBVIEW":
            self.textview.RunScript("scrollTo(0, 0)")
        self.view_pos = 0
        if self.msgmode != "HTML":
            self.textview.SetFocus()

    def goto_bottom(self):
        """Go to the bottom of the page"""
        if self.msgmode == "TEXT":
            self.textview.SetInsertionPointEnd()
        elif self.msgmode == "STC":
            self.textview.DocumentEnd()
        elif self.msgmode == "HTML":
            self.textview.Freeze()
            self.textview.ScrollPages(sys.maxsize)
            self.textview.Thaw()
        elif self.msgmode == "WEBVIEW":
            self.textview.RunScript(
                "scrollTo(0, document.body.scrollHeight||"
                "document.documentElement.scrollHeight)"
            )
        self.view_pos = 1
        if self.msgmode != "HTML":
            self.textview.SetFocus()

    def show_view_pos_button(self, state=True):
        """Show go buttons"""
        self.toggle_view_pos_btn.Show(state)
        self.Update()

    def show_extra_button(self, state=True):
        """Show an extra button"""
        self.extrabut.Show(state)
        self.Update()

    def show_save_button(self, state=True):
        """Show a save button"""
        self.savebut.Show(state)
        self.Update()

    def show_cancel_button(self, state=True):
        """Show a cancel button"""
        self.cancelbut.Show(state)
        self.Update()

    def show_ok_button(self, state=True):
        """Show a ok button"""
        self.okbut.Show(state)
        self.Update()

    def show_all_buttons(self, state=True):
        """Show all buttons"""
        for btn in (
            self.show_view_pos_button,
            self.show_extra_button,
            self.show_save_button,
            self.show_cancel_button,
            self.show_ok_button,
        ):
            btn(state)

    def set_extra_button_text(self, text):
        """Set the extra button text"""
        self.extrabut.SetLabel(text)
        self.Update()

    def set_save_button_text(self, text):
        """Set the save button text"""
        self.savebut.SetLabel(text)
        self.Update()

    def set_cancel_button_text(self, text):
        """Set the cancel button text"""
        self.cancelbut.SetLabel(text)
        self.Update()

    def set_ok_button_text(self, text):
        """Set the ok button text"""
        self.okbut.SetLabel(text)
        self.Update()

    def set_message_storage(self, path):
        """Set the default message storage path if the save button is pressed"""
        self.msg_storage = path

    def set_message(self, message=""):
        """Set a new message"""
        self.message = message
        if self.msgmode == "TEXT":
            self.textview.SetValue(message)
        elif self.msgmode == "STC":
            self.textview.SetText(message)
        elif self.msgmode == "HTML":
            self.textview.SetPage(message)
        elif self.msgmode == "WEBVIEW":
            self.textview.SetPage(message, "")
        self.Update()

    def append_message(self, append_message=""):
        """Adds a message at the end of the current message"""
        self.message += append_message
        if self.msgmode == "TEXT":
            self.textview.AppendText(append_message)
            self.textview.ShowPosition(self.textview.GetLastPosition())
        elif self.msgmode == "STC":
            self.textview.AppendText(append_message)
            self.textview.DocumentEnd()
            self.textview.EnsureCaretVisible()
        elif self.msgmode == "HTML":
            self.textview.SetPage(self.message)
        elif self.msgmode == "WEBVIEW":
            self.textview.SetPage(self.message, "")
        self.Update()

    def get_message(self):
        """Get the message"""
        return self.message

    def get_modified_message(self):
        """Get the [eventually] modified message"""
        if self.msgmode == "TEXT":
            return self.textview.GetValue()
        elif self.msgmode == "STC":
            return self.textview.GetText()
        elif self.msgmode == "HTML":
            return self.message
        elif self.msgmode == "WEBVIEW":
            return self.message

    def extra(self, evt):
        """The function to the extra button"""
        self.close_window(evt)

    def save(self, evt):
        """Save the message on the storage"""
        if self.msgmode in ("TEXT", "STC"):
            ext = ".txt"
        else:
            ext = ".html"

        if self.msg_storage:
            dname, name = os.path.split(self.msg_storage)
        else:
            dname, name = os.path.expanduser("~"), "message" + ext

        fdlg = wx.FileDialog(
            self,
            _("Save text"),
            dname,
            name,
            wildcard=_("All files") + "|*",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        )
        if fdlg.ShowModal() == wx.ID_OK:
            path = fdlg.GetPath()

            with open(path, "w", encoding="utf-8") as f:
                f.write(self.get_modified_message())

    def commit(self, evt):
        """The function to the ok button"""
        self.close_window(evt)

    def close_window(self, evt):
        """The function to the close button"""
        if self.parent and self.IsModal():
            self.EndModal(evt.GetId())
        else:
            self.SetReturnCode(evt.GetId())
            self.Destroy()
