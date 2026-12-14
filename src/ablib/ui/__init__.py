"""wx dialogs and controls."""

from typing import cast

import wx


def top_window() -> wx.TopLevelWindow:
    """Return the top window of the running application.

    The wx stubs type ``wx.GetApp()`` as ``AppConsole`` and its top window as
    ``Window``; a GUI application has a ``wx.App`` with a top-level window.
    """
    app = cast("wx.App", wx.GetApp())
    return cast("wx.TopLevelWindow", app.GetTopWindow())
