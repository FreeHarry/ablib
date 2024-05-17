# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib import PKG_INFO
from ablib.ui import aboutdlg as aboutdlg

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_aboutdlg(self):
        dlg = aboutdlg.get_dlg(self.frame, "Hello world!", PKG_INFO)
        if wtc.SHOW_WIDGETS:
            dlg.CenterOnScreen()
            dlg.Show()
        dlg.Destroy()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
