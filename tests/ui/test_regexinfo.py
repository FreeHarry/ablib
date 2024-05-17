# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import regexinfo as regexinfo

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_regexinfo_calc_dialog(self):
        dlg = regexinfo.InfoDialog(self.frame)
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
