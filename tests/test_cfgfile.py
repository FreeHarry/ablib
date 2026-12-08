# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import logging
import time
import unittest

import wx

from ablib import cfgfile as cfgfile
from tests import CACHE_DIR
from tests.data import sample_options

logger = logging.getLogger(__name__)


class BaseTests(unittest.TestCase):
    def test_save_load_options(self):
        path = CACHE_DIR / "options.cfg"

        starttime = time.perf_counter()
        opt1 = cfgfile.CfgFile(path, save_at_system_exit=False)
        opt1.update(sample_options())
        opt1.save()
        savetime = time.perf_counter() - starttime

        starttime = time.perf_counter()
        opt2 = cfgfile.CfgFile(path, save_at_system_exit=False)
        opt2.load()
        loadtime = time.perf_counter() - starttime

        logger.debug(
            f"Times for loading/saving options from '{path}' "
            f"needs {loadtime:f}/{savetime:f} seconds."
        )

        self.assertEqual(opt1, opt2)

    def test_load_legacy(self):
        path = CACHE_DIR / "legacy_options"
        path.write_text(
            "# app - configuration file\n\n"
            "'colour' = (255, 0, 0)\n"
            "'list' = ['a',\n"
            "  ~ 'b']\n"
            "'path' = 'c:\\\\temp'\n",
            encoding="utf-8",
        )
        options = cfgfile.load_legacy(path)
        self.assertEqual(
            options,
            {"colour": (255, 0, 0), "list": ["a", "b"], "path": "c:\\temp"},
        )

    def test_load_legacy_special_lines(self):
        path = CACHE_DIR / "legacy_options_special"
        path.write_text("'a=b' = 'x = y'\n", encoding="utf-8")
        self.assertEqual(cfgfile.load_legacy(path), {"a=b": "x = y"})

        path.write_text("~ 'b']\n'a' = 1\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            cfgfile.load_legacy(path)

    def test_wx_colour(self):
        transformer = cfgfile.DataTransformer()
        colour = wx.Colour(10, 20, 30)
        json_str = transformer.to_json({"colour": colour})
        self.assertEqual(transformer.to_py(json_str)["colour"], colour)


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
