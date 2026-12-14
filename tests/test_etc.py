# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib import etc as etc
from ablib.img import embed
from tests import CACHE_DIR


class BaseTests(unittest.TestCase):
    def test_getimgdatastr(self):
        path = CACHE_DIR / "image.bin"
        path.write_bytes(b"\x00\x01\x02")
        self.assertEqual(
            embed.getimgdatastr(str(path)), "image = (\n'AAEC')\n\n"
        )
        expected = "image = (\n'AAEC')\n\n" * 2
        self.assertEqual(embed.getimgdatastr([path, path]), expected)
        self.assertEqual(embed.getimgdatastr(path, path), expected)

    def test_rfunc(self):
        func = etc.rfunc(lambda *a, **kw: (a, kw), 1, x=1)
        self.assertEqual(func("evt"), (("evt", 1), {"x": 1}))
        self.assertEqual(func("evt", x=2), (("evt", 1), {"x": 2}))

    def test_lfunc(self):
        func = etc.lfunc(lambda *a, **kw: (a, kw), 1, x=1)
        self.assertEqual(func("evt"), ((1, "evt"), {"x": 1}))
        self.assertEqual(func("evt", x=2), ((1, "evt"), {"x": 2}))

    def test_ffunc(self):
        func = etc.ffunc(lambda *a, **kw: (a, kw), 1, x=1)
        self.assertEqual(func("evt", x=2), ((1,), {"x": 1}))

    def test_read_text_compat(self):
        path = CACHE_DIR / "compat.txt"
        path.write_text("Größe", encoding="utf-8")
        self.assertEqual(etc.read_text_compat(path), "Größe")
        path.write_text("Größe", encoding=etc.WIN_ENCODING)
        self.assertEqual(etc.read_text_compat(path), "Größe")


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
