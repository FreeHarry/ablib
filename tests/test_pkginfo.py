# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib import pkginfo as pkginfo

# Various possible version variants in correct sort order
_version_variants = [
    "0",
    "0.0",
    "0.9",
    "1.0.dev456",
    "1.0.dev458",
    "1.0.dev459",
    "1.0a1",
    "1.0a1",
    "1.0a2.dev456",
    "1.0a2.dev875",
    "1.0a2.dev999",
    "1.0a2",
    "1.0a3",
    "1.0a12.dev456",
    "1.0a12",
    "1.0b1.dev456",
    "1.0b1",
    "1.0b2",
    "1.0b2.post345.dev456",
    "1.0b2.post345",
    "1.0rc1.dev456",
    "1.0rc1",
    "1.0",
    "1.0.post2.dev333",
    "1.0.post2",
    "1.1a1",
    "1.1.0.1",
    "2",
    "2012.1",
    "2012.2",
    "2012.3",
]


class BaseTests(unittest.TestCase):
    def test_version(self):
        ver = pkginfo.Version
        self.assertEqual(ver("1.1.0.0a1"), ver("1.1a1"))
        self.assertTrue(ver("1.0.post2") > ver("1.0.post2.dev333"))
        self.assertTrue(ver("1.0") > ver("1.0rc1"))
        self.assertTrue(ver("1.0") > ver("1.0.dev456"))
        self.assertTrue(ver("1.0b1").is_prerelease)
        self.assertTrue(ver("1.0.dev1").is_prerelease)
        self.assertTrue(ver("1.0b2.post1").is_postrelease)
        self.assertTrue(ver("1.0a12.dev1").is_devrelease)

    def test_version_order(self):
        versions = [pkginfo.Version(v) for v in _version_variants]
        other = sorted(versions)
        self.assertEqual(versions, other)

    def test_invalid_date(self):
        with self.assertRaises(TypeError):
            pkginfo.Date("1970-01")
        with self.assertRaises(ValueError):
            pkginfo.Date("aaa")


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
