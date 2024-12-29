# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

import wx

from ablib.ui import msgdialog as msgdialog
from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_msgdialog(self):
        extra_buttons = [(wx.NewIdRef(), b) for b in ("Extra 1",)]
        dlg = msgdialog.MsgDlg(
            self.frame,
            "Hello world! Juhu! Fine!",
            "Info!",
            checks=[("Save", 1), ("Delete", 0), ("Load", 1)],
            extra_buttons=extra_buttons + [None],
            style=wx.OK
            | wx.YES_NO
            | wx.CANCEL
            | wx.CENTRE
            | wx.ICON_INFORMATION,
        )
        dlg.set_buttons_style(wx.BU_EXACTFIT)
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
