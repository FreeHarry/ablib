# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""Contains tests to the designated module."""

import threading
import unittest

import wx

from ablib.ui import console as console
from ablib.ui import top_window
from tests.ui import wtc


class ConsoleDialog(wx.Dialog):
    def __init__(self, parent, title):
        super().__init__(
            parent,
            -1,
            title,
            (-1, -1),
            (500, 300),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.SetIcon(top_window().GetIcon())

        self.Bind(wx.EVT_CLOSE, self.close_window)

        self.console = console.Console(self, "")
        self.textout = console.RedirectTextOut(self.console)

        self.test_btn1 = wx.Button(self, -1, "Test")
        self.Bind(wx.EVT_BUTTON, self.test_output, self.test_btn1)

        self.test_btn2 = wx.Button(self, -1, "Test in thread")
        self.Bind(wx.EVT_BUTTON, self.test_output_in_thread, self.test_btn2)

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.test_btn1, 0, wx.EXPAND | wx.ALL, 2)
        sizer.Add(self.test_btn2, 0, wx.EXPAND | wx.ALL, 2)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(self.console, 1, wx.EXPAND | wx.ALL, 5)
        sizer2.Add(sizer, 0, wx.ALL, 5)

        self.SetAutoLayout(True)
        self.SetSizer(sizer2)
        self.Layout()

    def test_output(self, evt):
        self.console.Clear()
        self.textout.thread_save = False
        self.write()

    def test_output_in_thread(self, evt):
        self.console.Clear()
        self.textout.thread_save = True
        new_thread = threading.Thread(target=self.write)
        new_thread.daemon = True
        new_thread.start()

    def write(self):
        self.log("Hello world!")
        for i in range(20):
            self.log(str(i))

        self.log()
        for i in range(1001):
            self.log(str(i), end="\r")

        self.log()
        for i in range(10001):
            self.log(str(i), end="\r")

        self.log()
        self.log("It works!")
        self.log("...")
        self.log("Still works ...")
        self.log("Special chars: \xf6\xe4\xfc\xdf\xb2\xb3\x80@^^ ...")
        self.log("Unicode chars: ♥♫☻♥♫☻ ...")
        self.log("Perfect!")

    def log(self, messages="", end="\n"):
        if isinstance(messages, str):
            messages = [messages]
        for msg in messages:
            print(msg, end=end, file=self.textout)

    def close_window(self, evt):
        self.Destroy()


class BaseTests(wtc.WidgetTestCase):
    def test_console(self):
        dlg = ConsoleDialog(self.frame, "Console test")
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
