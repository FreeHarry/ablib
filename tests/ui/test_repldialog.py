# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import repldialog as repldialog

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_repldialog(self):
        msg = ("WANT YOU REPLACE", "yourself", "WITH", "nothing?")
        dlg = repldialog.ReplDialog(self.frame, "Replace?", msg="\n".join(msg))
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
