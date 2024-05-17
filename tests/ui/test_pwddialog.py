# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import pwddialog as pwddialog

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_pwddialog(self):
        dlg = pwddialog.PwdDialog(
            self.frame, "Hello world!", "Empty", "Message"
        )
        dlg.show_cancel_button()
        dlg.set_ok_button_text("I'am a new ok-label")
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
