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
