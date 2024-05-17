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

from ablib import ospath as ospath

from tests import TEST_PKG_DIR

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


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
