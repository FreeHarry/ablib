# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import copydialog as copydialog

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_copydialog(self):
        dlg = copydialog.CopyDialog(self.frame, "Hello world!", "Copy ...")
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
