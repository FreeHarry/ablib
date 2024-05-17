# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import checkdialog as checkdialog

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_checkdialog(self):
        choices = ["Africa", "Europe", "America", "Asia", "Australia"]
        dlg = checkdialog.CheckDialog(
            self.frame, "Hello world!", "Continents", choices
        )
        dlg.set_selection([1, 3])
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
