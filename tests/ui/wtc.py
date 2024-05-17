# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
A testcase that will create an app and frame for various widget test
modules to use. They can inherit from this class to save some work. This
is also good for test cases that just need to have an application object
created.

Some pieces of code are copied from wxPython unittests.
"""

import unittest

import wx

SHOW_WIDGETS = True
DISPLAY_TIME = 1000


class WidgetTestCase(unittest.TestCase):
    def setUp(self):
        self.app = wx.GetApp() or wx.App()
        wx.Log.SetActiveTarget(wx.LogStderr())
        self.frame = wx.Frame(
            None,
            title="WidgetTest: {}".format(self.__class__.__module__),
        )
        self.frame.PostSizeEvent()
        if SHOW_WIDGETS:
            self.frame.CenterOnScreen()
            self.frame.Show()
            self.frame.Hide()

    def tearDown(self):
        def _cleanup():
            for tlw in wx.GetTopLevelWindows():
                if tlw:
                    if isinstance(tlw, wx.Dialog) and tlw.IsModal():
                        tlw.EndModal(0)
                        wx.CallAfter(tlw.Destroy)
                    else:
                        tlw.Close(force=True)
            wx.WakeUpIdle()

        self.timer = wx.PyTimer(_cleanup)
        self.timer.StartOnce(DISPLAY_TIME if SHOW_WIDGETS else 100)
        self.app.MainLoop()
