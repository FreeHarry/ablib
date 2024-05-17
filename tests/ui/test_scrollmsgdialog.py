# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import scrollmsgdialog as scrollmsgdialog

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_scrollmsgdialog(self):
        with open(__file__, "r", encoding="utf-8") as f:
            msg = f.read()
        for mode in ["TEXT", "STC", "HTML", "WEBVIEW"]:
            dlg = scrollmsgdialog.ScrolledMessageDialog(
                self.frame, "Title", msg, msgmode=mode
            )
            dlg.show_cancel_button()
            if wtc.SHOW_WIDGETS:
                dlg.CenterOnScreen()
                dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
