# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib import etc as etc
from tests import CACHE_DIR


class BaseTests(unittest.TestCase):
    def test_getimgdatastr(self):
        path = CACHE_DIR / "image.bin"
        path.write_bytes(b"\x00\x01\x02")
        self.assertEqual(etc.getimgdatastr(str(path)), "image = (\n'AAEC')\n\n")


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
