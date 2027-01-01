"""Sizes relative to the system font, using only native wx functions."""

from collections.abc import Iterable
from typing import cast, overload

import wx

# Char height of the default font at 96 dpi, where icons have their base size
REF_CHAR_HEIGHT = 19

#: Default edge length of an icon in DIP at 96 dpi, see :func:`icon_size`.
ICON_BASE = 16

# A size as wx takes it
type SizeSpec = wx.Size | tuple[int, int]


def size_tuple(size: SizeSpec | Iterable[int]) -> tuple[int, int]:
    """Return the size, e.g. a :class:`wx.Size`, as (width, height)."""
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

    Dialog units grow with the font of the window. The value is a number or a
    size like (width, height); -1 is preserved.
    """
    if isinstance(value, (int, float)):
        if value == -1:
            return -1
        return win.ConvertDialogToPixels(wx.Size(round(value), -1)).width
    return win.ConvertDialogToPixels(wx.Size(*size_tuple(value)))


def icon_size(base: int = ICON_BASE) -> wx.Size:
    """Return the icon size in DIP that fits the system font.

    ``base`` is the edge length at 96 dpi, which is also the minimum.
    """
    dc = wx.ScreenDC()
    dc.SetFont(wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT))
    # The static form (size, window) is missing in the wx stubs
    height = wx.Window.ToDIP(wx.Size(0, dc.GetCharHeight()), None).height  # ty: ignore[no-matching-overload]
    edge = max(base, round(base * height / REF_CHAR_HEIGHT / 4) * 4)
    return wx.Size(edge, edge)


def _add(size: wx.Size, other: wx.Size) -> wx.Size:
    # The wx stubs miss the operators of Size
    return wx.Size(size.width + other.width, size.height + other.height)


def fit_notebook_pages(win: wx.Window, notebook: wx.BookCtrlBase) -> None:
    """Enlarge the shown window if a notebook page is below its best size.

    GTK underestimates the height of the tabs. ``win`` must be fitted to its
    sizer and contain the notebook.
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
            notebook.SetMinSize(_add(notebook.GetSize(), missing))
            minsize = win.GetMinSize()  # a copy
            if minsize.width > 0 and minsize.height > 0:
                win.SetMinSize(_add(minsize, missing))
            win.SetSize(_add(win.GetSize(), missing))
            win.Layout()

    win.Bind(wx.EVT_SHOW, grow_after_show)
