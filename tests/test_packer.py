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
from pathlib import Path

from ablib import packer as packer

from tests import CACHE_DIR

logger = logging.getLogger(__name__)


class BaseTests(unittest.TestCase):
    def test_zip_unzip(self):
        fname = CACHE_DIR / "archive_test.zip"
        archive_fname = "archive_test_member"
        archive_comment = "Hello world!"
        member1 = Path(__file__)
        member2 = CACHE_DIR / archive_fname

        starttime = time.perf_counter()

        fzip = packer.ZipFile(fname, "w", 7)
        fzip.zip(member1, archive_fname, lambda x: None)
        fzip.set_archive_comment(archive_comment)
        fzip.close()

        funzip = packer.ZipFile(fname, "r", 7)
        funzip.unzip(archive_fname, member2, lambda x: None)
        archive_comment_inp = funzip.get_archive_comment()
        funzip.close()

        runtime = time.perf_counter() - starttime

        logger.debug(
            f"Packing and unpacking of '{member1}' "
            f"needs {runtime:f} seconds."
        )

        self.assertEqual(archive_comment, archive_comment_inp)
        self.assertEqual(member1.read_text("utf-8"), member2.read_text("utf-8"))


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
