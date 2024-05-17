# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import finddialog as finddialog

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_finddialog(self):
        dlg = finddialog.FindReplaceDialog(self.frame, insel=True)
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()

    def test_texteditdialog(self):
        dlg = finddialog.TextEditDialog(self.frame, "Title", "Text...")
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
