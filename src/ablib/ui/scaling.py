"""Sizes relative to the system font, using only native wx functions."""

from collections.abc import Iterable
from typing import cast, overload

import wx

# Char height of the default font at 96 dpi, where the icons have 16 pixels
REF_CHAR_HEIGHT = 19

# A size as wx takes it
type SizeSpec = wx.Size | tuple[int, int]


def size_tuple(size: SizeSpec | Iterable[int]) -> tuple[int, int]:
    """Return the size as tuple (width, height), e.g. from a wx.Size."""
    if isinstance(size, wx.Size):
        return size.Get()
    # A width and a height; other lengths fail later, as they always did
    return cast("tuple[int, int]", tuple(size))


@overload
def dlu(win: wx.Window, value: float) -> int: ...
@overload
def dlu(win: wx.Window, value: SizeSpec) -> wx.Size: ...
def dlu(win: wx.Window, value: float | SizeSpec) -> int | wx.Size:
    """Convert dialog units to pixels.

    Dialog units grow with the font.

    :param win: Related window.
    :param value: A number or a size like (width, height); -1 is preserved.
    """
    if isinstance(value, (int, float)):
        if value == -1:
            return -1
        return win.ConvertDialogToPixels(wx.Size(round(value), -1)).width
    return win.ConvertDialogToPixels(wx.Size(*size_tuple(value)))


def icon_size() -> wx.Size:
    """Return the icon size in DIP, which fits to the system font."""
    dc = wx.ScreenDC()
    dc.SetFont(wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT))
    # The static form (size, window) is missing in the wx stubs
    height = wx.Window.ToDIP(wx.Size(0, dc.GetCharHeight()), None).height  # ty: ignore[no-matching-overload]
    edge = max(16, round(16 * height / REF_CHAR_HEIGHT / 4) * 4)
    return wx.Size(edge, edge)


def fit_notebook_pages(win: wx.Window, notebook: wx.BookCtrlBase) -> None:
    """Enlarge the shown window if a notebook page is below its best size.

    GTK underestimates the height of the tabs.

    :param win: Window fitted to its sizer.
    :param notebook: Notebook within the window.
    """

    def grow_after_show(evt: wx.ShowEvent) -> None:
        evt.Skip()
        if evt.IsShown():
            win.Unbind(wx.EVT_SHOW, handler=grow_after_show)
            wx.CallAfter(grow)

    def grow() -> None:
        if not win or not notebook:
            return
        missing = wx.Size(0, 0)
        for i in range(notebook.GetPageCount()):
            page = notebook.GetPage(i)
            best_size, cur_size = page.GetBestSize(), page.GetSize()
            missing.IncTo(
                wx.Size(
                    best_size.width - cur_size.width,
                    best_size.height - cur_size.height,
                )
            )
        if missing != wx.Size(0, 0):
            # The stubs miss the Size operators
            notebook.SetMinSize(notebook.GetSize() + missing)  # ty: ignore[unsupported-operator]
            minsize = win.GetMinSize()  # a copy
            if minsize.width > 0 and minsize.height > 0:
                win.SetMinSize(minsize + missing)  # ty: ignore[unsupported-operator]
            win.SetSize(win.GetSize() + missing)  # ty: ignore[unsupported-operator]
            win.Layout()

    win.Bind(wx.EVT_SHOW, grow_after_show)
