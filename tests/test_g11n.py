# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import os
import unittest

from ablib import g11n as g11n


class BaseTests(unittest.TestCase):
    def test_storing_languages(self):
        langfile = "language"
        g11n.set_languages_to_file(langfile, ["de"])
        result = g11n.get_languages_from_file(langfile, ["pt", "en"])
        os.remove(langfile)
        self.assertEqual(result, ["de", "en"])


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
