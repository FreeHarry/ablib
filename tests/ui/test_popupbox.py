# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import popupbox as popupbox

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_popupbox(self):
        choices = ["one", "two", "three", "four", "five"]
        rect = self.frame.GetRect()
        dlg = popupbox.ListBox(
            self.frame, choices, rect=rect, show_searchctrl=True
        )
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
