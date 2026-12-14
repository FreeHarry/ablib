# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import logging
import os
import time
import unittest

from ablib import ospath as ospath
from tests import CACHE_DIR, TEST_PKG_DIR

logger = logging.getLogger(__name__)


class BaseTests(unittest.TestCase):
    def test_dir_walk_and_output(self):
        path = TEST_PKG_DIR.parent

        starttime = time.perf_counter()
        info = ospath.Info(
            path,
            fp=ospath.Filter(include=["*"], exclude=["*.pyc"]),
            subdir=True,
        )
        info.update()
        runtime = time.perf_counter() - starttime

        logger.debug(
            f"Searching recursive in '{path}' needs {runtime:f} seconds."
        )
        logger.debug(
            "{} is {} or {} or {} or {} or in auto mode {}".format(
                "Size",
                ospath.kb(info.size),
                ospath.mb(info.size, 3),
                ospath.gb(info.size, 6),
                ospath.tb(info.size, 9),
                ospath.ab(info.size, True),
            )
        )
        for typ, buf in [
            ("Empty dirs", info.emptydirs),
            ("Dirs", info.dirs),
            ("Files", info.files),
            ("Errors", info.errors),
        ]:
            firstitem = f"'{list(buf.keys())[0]}', ..." if buf else None
            logger.debug(f"{typ} {len(buf)} ({firstitem})")


class PatternTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = CACHE_DIR / "dirs2pattern"
        for name in ("[old]", "o", "abc", "axc", "abc/sub"):
            (cls.root / name).mkdir(parents=True, exist_ok=True)
        (cls.root / "file.txt").write_text("", encoding="utf-8")

    def dirs(self, pattern):
        found = ospath.get_dirs2pattern(str(self.root / pattern))
        return sorted(os.path.relpath(p, self.root) for p in found)

    def test_wildcards(self):
        self.assertEqual(self.dirs("a?c"), ["abc", "axc"])
        self.assertEqual(self.dirs("*b*"), ["abc"])
        self.assertEqual(self.dirs("*/sub"), [os.path.join("abc", "sub")])

    def test_brackets_are_literal(self):
        self.assertEqual(self.dirs("[old]"), ["[old]"])
        self.assertEqual(self.dirs("[o*"), ["[old]"])
        self.assertEqual(self.dirs("*]"), ["[old]"])

    def test_without_wildcard(self):
        self.assertEqual(self.dirs("abc"), ["abc"])
        self.assertEqual(self.dirs("missing"), [])

    def test_optimize_filterstr(self):
        self.assertEqual(ospath.get_optimize_filterstr("abc"), "*abc*")
        self.assertEqual(ospath.get_optimize_filterstr("a?c"), "a?c")
        self.assertEqual(ospath.get_optimize_filterstr(""), "")

    def test_size_units(self):
        self.assertEqual(ospath.kb(1), "1 KB")
        self.assertEqual(ospath.mb(1_500_000, 1), "1.5 MB")
        self.assertEqual(ospath.b(12), "12 B")
        self.assertEqual(ospath.ab(2_000_000_000), "2.0 GB")


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
