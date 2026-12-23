"""wx dialogs and controls."""

from typing import cast

import wx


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
