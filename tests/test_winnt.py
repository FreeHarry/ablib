# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import logging
import os
import unittest
from pathlib import Path

from tests import CACHE_DIR

if os.name == "nt":
    from ablib import winnt as winnt
else:
    winnt = None


logger = logging.getLogger(__name__)


class BaseTests(unittest.TestCase):
    def test_process_info(self):
        if not winnt:
            return

        process = winnt.Process()

        logger.debug(process.get_names())
        logger.debug(process.get_pids())
        logger.debug(process.get_name2pid(0))
        logger.debug(process.get_pids2name("python.exe"))
        logger.debug(process.get_child_pids(0))

        for name in ["chrome.exe", "python.exe", "cmd.exe"]:
            for pid in process.get_pids2name(name):
                logger.debug(
                    (
                        name,
                        pid,
                        process.get_property_value(pid, "ExecutablePath"),
                    )
                )

    def test_shortcut_creation(self):
        if not winnt:
            return

        shortcut_path = CACHE_DIR / "shortcut-test.lnk"
        shortcut_target = Path(".").resolve()

        logger.debug(
            f"Shortcut '{shortcut_path}' has target to '{shortcut_target}'."
        )

        mslink1 = winnt.Link()
        mslink1.set_path(str(shortcut_target))
        mslink1.set_arguments("-a %1")
        mslink1.set_description("Hello world!")
        mslink1.save(str(shortcut_path))
        logger.debug(f"Save => {mslink1.get_path()}")

        mslink2 = winnt.Link()
        mslink2.load(str(shortcut_path))
        logger.debug(f"Load => {mslink1.get_path()}")

        self.assertEqual(mslink1.get_path(), mslink2.get_path())
        self.assertEqual(mslink1.get_arguments(), mslink2.get_arguments())
        self.assertEqual(mslink1.get_description(), mslink2.get_description())


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
