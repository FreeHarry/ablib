# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Tests

1. Change working directory to the parent of folder 'tests'
2. Just call: ``python -m unittest``

Form more info see ...
https://docs.python.org/3/library/unittest.html#command-line-interface
"""

import logging
import os
from pathlib import Path

TEST_PKG_DIR = Path(__file__).parent
CACHE_DIR = TEST_PKG_DIR / "cache"
RESOURCES_DIR = TEST_PKG_DIR / "resources"
LOGFILE = CACHE_DIR / "tests.log"

# The cache folder holds the test output; it isn't under version control.
CACHE_DIR.mkdir(exist_ok=True)

# Remove the logfile, so we will have always only the current output.
if LOGFILE.exists():
    os.remove(LOGFILE)

# Init logging
logging.basicConfig(
    filename=LOGFILE,
    format=(
        "%(asctime)s %(name)30s:%(lineno)-4s %(funcName)30s "
        "[%(levelname)-8s] %(message)s"
    ),
    datefmt="%Y-%m-%d %H:%M:%S",
    level=logging.DEBUG,
)
