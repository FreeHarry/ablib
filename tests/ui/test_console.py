# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import console as console

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_console(self):
        dlg = console.TestDialog(self.frame, "Console test")
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
