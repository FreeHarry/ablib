# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Shows a busy window with some extra functionality to the default from
wxPython.
"""

import logging
import threading
import time

import wx

logger = logging.getLogger(__name__)


class BusyWindow(wx.Dialog):
    def __init__(
        self,
        parent,
        msg,
        timeout=0,
        show2mouse=False,
        blocking=False,
        close_on_loosing_focus=False,
        border=30,
        pos=None,
        transparency=None,
    ):
        """
        Shows a busy window. If 'timeout' and 'no close_on_loosing_focus' not
        given you must close/destroy the window for yourself!

        parent = parent window
        msg = message to show in window
        timeout = timeout in seconds to close the window. Is no timeout is
                  given than the user itself must close the window.
        show2mouse = is it True shows the window at current mouse position.
                     Else center the window to parent or screen, if no parent
                     was given
        blocking = if blocking is True shows the window modal, else not
        close_on_loosing_focus = close window immediately, if it loose her
                                 focus
        border = border size arround the text
        pos = shows the window at the given position
        transparency = None or an alpha value between 0..255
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

    def __loose_focus(self, evt):
        """Set window to closing state"""
        self.__close = True
        evt.Skip()

    def __yield(self):
        """Do savely control pending messages in the windowing system"""
        try:
            wx.GetApp().SafeYield(None, onlyIfNeeded=True)
        except Exception as err:
            logger.debug(err)

    def __close_window(self):
        """
        Close the window at timeout, if that was given and not close on
        loosing focus
        """
        remain, interval = (self.timeout or float("inf")), 0.5
        while not self.__close and remain > 0:
            wx.CallAfter(self.SetFocus)
            wx.CallAfter(self.__yield)
            time.sleep(interval)
            remain -= interval

        if self.blocking:
            wx.CallAfter(self.EndModal, 0)
        wx.CallAfter(self.Destroy)
