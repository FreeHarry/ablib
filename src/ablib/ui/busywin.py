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

        Without ``timeout`` and ``close_on_loosing_focus``, the caller must
        close or destroy the window.

        :param parent: Parent window.
        :param msg: Message to show in the window.
        :param timeout: Time in seconds until the window closes; 0 for no limit.
        :param show2mouse: Show the window at the mouse position, else centre
            it on the parent, or on the screen without parent.
        :param blocking: Show the window modally.
        :param close_on_loosing_focus: Close the window as soon as it loses
            focus.
        :param border: Width of the border around the text.
        :param pos: Position of the window.
        :param transparency: Alpha value from 0 to 255; `None` is opaque.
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

        if transparency is not None:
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
        """Mark the window for closing."""
        self.__close = True
        evt.Skip()

    def __yield(self) -> None:
        """Process pending GUI events."""
        try:
            # wx accepts None as window; the stubs don't
            app = cast("wx.App", wx.GetApp())
            app.SafeYield(None, onlyIfNeeded=True)  # ty: ignore[invalid-argument-type]
        except Exception as err:
            logger.debug(err, exc_info=True)  # yield is optional

    def __keep_focus(self) -> None:
        """Keep the focus, unless the caller has destroyed the window."""
        if self:
            self.SetFocus()
            self.__yield()

    def __finish(self) -> None:
        """Destroy the window, unless the caller has done it."""
        if self:
            if self.IsModal():
                self.EndModal(0)
            self.Destroy()

    def __close_window(self) -> None:
        """Close the window at timeout, unless it closes on losing focus."""
        remain, interval = (self.timeout or float("inf")), 0.5
        while self and not self.__close and remain > 0:
            wx.CallAfter(self.__keep_focus)
            time.sleep(interval)
            remain -= interval
        wx.CallAfter(self.__finish)
