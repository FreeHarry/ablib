# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Initialize this package/project.

Pay attention to have this metadata not in contradiction to the information
within ``pyproject.toml``.
"""

import importlib.metadata
import tomllib
import logging
import sys
from pathlib import Path

PKGNAME = "ablib"

if hasattr(sys, "frozen"):
    INITFILE = Path(sys.executable).resolve()
    INITDIR = INITFILE.parent
    PKGDIR = INITDIR
    PROJDIR = INITDIR
else:
    INITFILE = Path(__file__).resolve()
    INITDIR = INITFILE.parent
    PKGDIR = INITDIR.parent
    PROJDIR = PKGDIR.parent

try:
    BUILD = str(int(INITFILE.stat().st_mtime))
except (OSError, ValueError):
    BUILD = ""

try:
    VERSION = importlib.metadata.version(PKGNAME)
except importlib.metadata.PackageNotFoundError:
    try:
        # If package is not installed nor in development mode, get version info
        # directly from 'pyproject.toml' file.
        with open(Path(PROJDIR, "pyproject.toml"), "rb") as f:
            VERSION = tomllib.load(f)["project"]["version"]
    except:
        raise AttributeError("Version info is inaccessible!")

# Combine metadata in one single map and provide it project wide.
PKG_INFO = dict(
    name=PKGNAME,
    title="Assorted Base Library",
    version=VERSION,
    brand="HCodeXX",
    build=BUILD,
    initfile=INITFILE,
    initdir=INITDIR,
    pkgdir=PKGDIR,
    projdir=PROJDIR,
)

# Prevents logging in the absence of logging configuration of the application
# that called this library.
logging.getLogger(__name__).addHandler(logging.NullHandler())
