"""Dialog with an html info page, and a button that opens it."""

import html
import string
from collections.abc import Callable, Mapping
from importlib import resources

import wx
from wx import html2 as webview

from ablib.ui import scaling, scrollmsgdialog, theme

# ============================================================================ #
# Html pages


def read_html(name: str, package: str = "ablib") -> str:
    """Return the html source 'resources/html/<name>.html' of the package."""
    path = resources.files(package).joinpath("resources", "html")
    return path.joinpath(f"{name}.html").read_text(encoding="utf-8")


def get_page(
    title: str, content: str, texts: Mapping[str, str] | None = None
) -> str:
    """Return an html page in font and colours of the system theme.

    ``content`` is the html source of the body, e.g. of :func:`read_html`. It is
    a :class:`string.Template`: ``texts`` are the plain texts for its
    placeholders, e.g. translations, and a dollar sign is written as ``$$``.
    Raise :exc:`KeyError` if a text is missing.
    """
    escaped = {key: html.escape(text) for key, text in (texts or {}).items()}
    if theme.is_dark():
        colors = {"link": "#82AAFF", "mark": "#FF7373", "scheme": "dark"}
    else:
        colors = {"link": "#0000EE", "mark": "#FF0000", "scheme": "light"}
    # The default colors of the system theme
    for key, idn in (
        ("fg", wx.SYS_COLOUR_WINDOWTEXT),
        ("bg", wx.SYS_COLOUR_WINDOW),
        ("grid", wx.SYS_COLOUR_GRAYTEXT),
    ):
        color = wx.SystemSettings.GetColour(idn)
        colors[key] = color.GetAsString(wx.C2S_HTML_SYNTAX)[:7]
    font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    return string.Template(read_html("page")).substitute(
        colors,
        title=html.escape(title),
        content=string.Template(content).substitute(escaped),
        font=f"'{font.GetFaceName()}', sans-serif",
        size=font.GetFractionalPointSize(),
    )


# ============================================================================ #
# Dialog and button

# Time in ms after which a page without a title is shown
SHOW_TIMEOUT = 500


class HtmlInfoDialog(scrollmsgdialog.ScrolledMessageDialog):
    """Dialog with an html page; its links open in the default browser."""

    def __init__(
        self,
        parent: wx.Window,
        title: str,
        page: str,
        size: wx.Size | None = None,
    ) -> None:
        """Create the dialog; ``page`` is html, e.g. of :func:`get_page`."""
        super().__init__(
            parent,
            title,
            page,
            msgmode="WEBVIEW",
            size=size or scaling.dlu(parent, (300, 160)),
        )

        self.SetEscapeId(wx.ID_NONE)

        # The web view is white until the page is loaded, which flashes in dark
        # themes. The title is the first sign of the page: before, an empty page
        # is loaded with the same events.
        item = self.GetSizer().GetItem(self.textview, recursive=True)
        item.SetFlag(item.GetFlag() | wx.RESERVE_SPACE_EVEN_IF_HIDDEN)
        self.textview.Hide()
        # Unlike a timer of the dialog, it may end after the dialog is closed
        wx.CallLater(SHOW_TIMEOUT, self.show_page)
        self.Bind(webview.EVT_WEBVIEW_TITLE_CHANGED, self.show_page)

        self.Bind(wx.EVT_CHAR_HOOK, self.keystroke_all)
        self.Bind(webview.EVT_WEBVIEW_NAVIGATING, self.open_link)

    def keystroke_all(self, evt: wx.KeyEvent) -> None:
        """Close the dialog with the escape key."""
        if evt.GetKeyCode() == wx.WXK_ESCAPE:
            if self.IsModal():
                self.EndModal(0)
            else:
                self.Destroy()
        evt.Skip()

    def show_page(self, evt: webview.WebViewEvent | None = None) -> None:
        """Show the page as soon as it has a title or the time is over."""
        if evt:
            evt.Skip()
            if not evt.GetString():
                return
        if self:  # false if it was closed in the meantime
            self.textview.Show()

    def open_link(self, evt: webview.WebViewEvent) -> None:
        """Open a web link in the default browser instead of the dialog."""
        url = evt.GetURL()
        if url.startswith(("http://", "https://")):
            evt.Veto()
            wx.LaunchDefaultBrowser(url)
        else:
            evt.Skip()


class HtmlInfoButton(wx.StaticBitmap):
    """Button that opens a :class:`HtmlInfoDialog`."""

    def __init__(
        self,
        parent: wx.Window,
        make_dialog: Callable[[wx.Window], HtmlInfoDialog],
        size: scaling.SizeSpec = (-1, -1),
    ) -> None:
        """Create the button; ``make_dialog`` gets it as parent."""
        bmp = wx.ArtProvider.GetBitmap(
            wx.ART_TIP, size=wx.Window.FromDIP(scaling.icon_size(), parent)
        )
        super().__init__(parent, -1, bmp, size=size)

        self.parent = parent
        self.make_dialog = make_dialog
        self.dlg: HtmlInfoDialog | None = None
        self._visit_cursor = wx.Cursor(wx.CURSOR_HAND)

        self.Bind(wx.EVT_MOTION, self.mouse_motion_event)
        self.Bind(wx.EVT_LEFT_DOWN, self.show_info)

    def mouse_motion_event(self, evt: wx.MouseEvent) -> None:
        """Show the link cursor over the button."""
        if evt.Moving():
            self.SetCursor(self._visit_cursor)
        else:
            self.SetCursor(wx.NullCursor)
        evt.Skip()

    def show_info(self, evt: wx.MouseEvent) -> None:
        """Show the info dialog."""
        self.show_dialog()
        evt.Skip()

    def show_dialog(self) -> HtmlInfoDialog:
        """Show the info dialog and return it; an existing one is used again.

        From a modal dialog, it is shown modal, too.
        """
        if not self.dlg:
            self.dlg = self.make_dialog(self)
            self.dlg.CenterOnParent()
        top = wx.GetTopLevelParent(self)
        if isinstance(top, wx.Dialog) and top.IsModal():
            self.dlg.ShowModal()  # a modal dialog blocks all other windows
        else:
            self.dlg.Show()
        return self.dlg
