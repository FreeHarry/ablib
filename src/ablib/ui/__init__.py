"""wx dialogs and controls."""

from typing import cast

import wx

# Part of a title bar that must be visible to drag the window, in DIP: the
# usual height, the smallest visible height and width
_TITLE_HEIGHT, _TITLE_MIN_HEIGHT, _TITLE_MIN_WIDTH = 24, 12, 100


def top_window() -> wx.TopLevelWindow:
    """Return the top window of the running application.

    The wx stubs type :func:`wx.GetApp` as :class:`wx.AppConsole` and its top
    window as :class:`wx.Window`; a GUI application has a :class:`wx.App` with a
    top-level window.
    """
    app = cast("wx.App", wx.GetApp())
    return cast("wx.TopLevelWindow", app.GetTopWindow())


def return_code(evt: wx.Event) -> int:
    """Return the dialog return code for a button or close event.

    It is the id of the button, or :data:`wx.ID_CANCEL` for a close event.
    """
    return wx.ID_CANCEL if isinstance(evt, wx.CloseEvent) else evt.GetId()


def is_reachable(
    win: wx.Window,
    pos: wx.Point | tuple[int, int],
    size: wx.Size | tuple[int, int],
) -> bool:
    """Return `True` if the user could drag the window at the position.

    Enough of its title bar must be on a monitor then. Check a saved position
    with it, as the monitors may have changed meanwhile.
    """
    x, y = pos
    width = size[0]
    title = (x, y, width, win.FromDIP(_TITLE_HEIGHT))
    min_width = min(width, win.FromDIP(_TITLE_MIN_WIDTH))
    min_height = win.FromDIP(_TITLE_MIN_HEIGHT)
    for i in range(wx.Display.GetCount()):
        visible = wx.Rect(*title).Intersect(wx.Display(i).GetClientArea())
        if visible.width >= min_width and visible.height >= min_height:
            return True
    return False
