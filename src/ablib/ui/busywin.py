"""Busy window with more features than the wxPython default."""

import logging
import threading
import time
from typing import cast

import wx

logger = logging.getLogger(__name__)


class BusyWindow(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window | None,
        msg: str,
        timeout: float = 0,
        show2mouse: bool = False,
        blocking: bool = False,
        close_on_loosing_focus: bool = False,
        border: int = 30,
        pos: wx.Point | tuple[int, int] | None = None,
        transparency: int | None = None,
    ) -> None:
        """Show a busy window.

        Without 'timeout' and 'close_on_loosing_focus', the caller must close
        or destroy the window!

        :param parent: Parent window.
        :param msg: Message to show in the window.
        :param timeout: Timeout in seconds to close the window; without it,
            the user must close the window.
        :param show2mouse: Show the window at the mouse position, else centre
            it on the parent, or on the screen without parent.
        :param blocking: Show the window modal.
        :param close_on_loosing_focus: Close the window as soon as it loses
            focus.
        :param border: Border size around the text.
        :param pos: Position of the window.
        :param transparency: `None` or an alpha value 0..255.
        """
        super().__init__(parent, -1, "", style=0)

        self.parent = parent
        self.timeout = timeout
        self.msg = msg
        self.show2mouse = show2mouse
        self.blocking = blocking
        self.close_on_loosing_focus = close_on_loosing_focus
        self.border = border

        self.st1 = wx.StaticText(self, -1, self.msg, size=(-1, -1))

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.st1, 1, wx.EXPAND | wx.ALL, self.border)

        if transparency:
            self.SetTransparent(transparency)
        self.SetAutoLayout(True)
        self.SetSizerAndFit(sizer)
        self.Layout()

        # Position on mouse
        if pos:
            self.SetPosition(pos)
        elif self.show2mouse:
            self.SetPosition(wx.GetMousePosition())
        else:
            self.CentreOnParent()

        # Set closing state
        self.__close = False
        if self.close_on_loosing_focus:
            self.st1.Bind(wx.EVT_KILL_FOCUS, self.__loose_focus)
        self.st1.SetFocus()

        # Start automatic closing mechanism
        if self.timeout or self.close_on_loosing_focus:
            closer = threading.Thread(target=self.__close_window)
            closer.daemon = True
            closer.start()

        # Set blocking mode
        if self.blocking:
            self.ShowModal()
        else:
            self.Show(True)
            self.Update()
            self.__yield()

    def __loose_focus(self, evt: wx.FocusEvent) -> None:
        """Set window to closing state."""
        self.__close = True
        evt.Skip()

    def __yield(self) -> None:
        """Do safely control pending messages in the windowing system."""
        try:
            # wx accepts None as window; the stubs don't
            app = cast("wx.App", wx.GetApp())
            app.SafeYield(None, onlyIfNeeded=True)  # ty: ignore[invalid-argument-type]
        except Exception as err:  # noqa: BLE001 - yield is optional
            logger.debug(err)

    def __close_window(self) -> None:
        """Close the window at timeout, unless it closes on losing focus."""
        remain, interval = (self.timeout or float("inf")), 0.5
        while not self.__close and remain > 0:
            wx.CallAfter(self.SetFocus)
            wx.CallAfter(self.__yield)
            time.sleep(interval)
            remain -= interval

        if self.blocking:
            wx.CallAfter(self.EndModal, 0)
        wx.CallAfter(self.Destroy)
