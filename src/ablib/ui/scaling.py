"""Sizes relative to the system font, using only native wx functions."""

import wx

# Char height of the default font at 96 dpi, where the icons have 16 pixels
REF_CHAR_HEIGHT = 19


def dlu(win, value):
    """Convert dialog units to pixels.

    Dialog units grow with the font.

    :param win: Related window.
    :param value: A number or a size like (width, height); -1 is preserved.
    """
    if isinstance(value, (int, float)):
        if value == -1:
            return -1
        return win.ConvertDialogToPixels(wx.Size(round(value), -1)).width
    return win.ConvertDialogToPixels(wx.Size(*value))


def icon_size():
    """Return the icon size in DIP, which fits to the system font."""
    dc = wx.ScreenDC()
    dc.SetFont(wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT))
    # The static form (size, window) is missing in the wx stubs
    height = wx.Window.ToDIP(wx.Size(0, dc.GetCharHeight()), None).height  # ty: ignore[no-matching-overload]
    edge = max(16, round(16 * height / REF_CHAR_HEIGHT / 4) * 4)
    return wx.Size(edge, edge)


def fit_notebook_pages(win, notebook):
    """Enlarge the shown window if a notebook page is below its best size.

    GTK underestimates the height of the tabs.

    :param win: Window fitted to its sizer.
    :param notebook: Notebook within the window.
    """

    def grow_after_show(evt):
        evt.Skip()
        if evt.IsShown():
            win.Unbind(wx.EVT_SHOW, handler=grow_after_show)
            wx.CallAfter(grow)

    def grow():
        if not win or not notebook:
            return
        missing = wx.Size(0, 0)
        for i in range(notebook.GetPageCount()):
            page = notebook.GetPage(i)
            best, size = page.GetBestSize(), page.GetSize()
            missing.IncTo(
                wx.Size(best.width - size.width, best.height - size.height)
            )
        if missing != wx.Size(0, 0):
            notebook.SetMinSize(notebook.GetSize() + missing)
            minsize = win.GetMinSize()  # a copy
            if minsize.width > 0 and minsize.height > 0:
                win.SetMinSize(minsize + missing)
            win.SetSize(win.GetSize() + missing)
            win.Layout()

    win.Bind(wx.EVT_SHOW, grow_after_show)
