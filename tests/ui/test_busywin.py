# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib.ui import busywin as busywin

from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_busywin(self):
        dlg = busywin.BusyWindow(self.frame, "Hello world!", 1)
        if not wtc.SHOW_WIDGETS:
            dlg.Hide()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
