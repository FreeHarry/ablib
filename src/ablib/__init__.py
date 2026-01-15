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
import logging
import sys
import tomllib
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

VERSION = None
PYPROJECT_TOML = Path(PROJDIR, "pyproject.toml")
if PYPROJECT_TOML.is_file(follow_symlinks=False):
    # If we do develop on the package, means the 'pyproject.toml' does exists,
    # obtain version directly from it.
    try:
        with open(PYPROJECT_TOML, "rb") as f:
            VERSION = tomllib.load(f)["project"]["version"]
    except Exception:
        pass
if not VERSION:
    # As fallback for all other situations, obtain version from metadata.
    try:
        # It can return 'None' for ill-defined metadata!
        VERSION = importlib.metadata.version(PKGNAME)
    except importlib.metadata.PackageNotFoundError:
        pass
    if not VERSION:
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
