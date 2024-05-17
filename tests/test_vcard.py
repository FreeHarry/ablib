# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import logging
import unittest

from ablib import vcard as vcard

from tests import RESOURCES_DIR

logger = logging.getLogger(__name__)


class BaseTests(unittest.TestCase):
    def test_read_vcard(self):
        path_v2_1 = RESOURCES_DIR / r"test_v2-1.vcf"
        path_v3_0 = RESOURCES_DIR / r"test_v3-0.vcf"

        reader = vcard.LimitedVcardReader()
        reader.read_vcard_files([path_v2_1])
        cards = reader.get_sorted_vcards()
        logger.debug(f"Read {len(cards)} cards in '{path_v2_1}'.")
        for card in cards:
            for line in str(card).splitlines():
                logger.debug(line)
            logger.debug("...")
            break

        reader = vcard.LimitedVcardReader()
        reader.read_vcard_files([path_v3_0])
        cards = reader.get_sorted_vcards()
        logger.debug(f"Read {len(cards)} cards in '{path_v3_0}'.")
        for card in cards:
            for line in str(card).splitlines():
                logger.debug(line)
            logger.debug("...")
            break


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
