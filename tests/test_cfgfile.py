# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import logging
import time
import unittest

from ablib import cfgfile as cfgfile

from tests import CACHE_DIR

logger = logging.getLogger(__name__)


class BaseTests(unittest.TestCase):
    def test_save_load_options(self):
        path = CACHE_DIR / "options.cfg"

        starttime = time.perf_counter()
        opt1 = cfgfile.CfgFile(path, save_at_system_exit=False)
        opt1.update(cfgfile._test_options())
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


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
