"""Initialize this package/project.

Pay attention to have this metadata not in contradiction to the information
within ``pyproject.toml``.
"""

import contextlib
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
    # On any error, the metadata below is the fallback.
    with contextlib.suppress(Exception), open(PYPROJECT_TOML, "rb") as f:
        VERSION = tomllib.load(f)["project"]["version"]
if not VERSION:
    # As fallback for all other situations, obtain version from metadata.
    # It can return 'None' for ill-defined metadata!
    with contextlib.suppress(importlib.metadata.PackageNotFoundError):
        VERSION = importlib.metadata.version(PKGNAME)
    if not VERSION:
        raise AttributeError("Version info is inaccessible!")

# Combine metadata in one single map and provide it project wide.
PKG_INFO = {
    "name": PKGNAME,
    "title": "Assorted Base Library",
    "version": VERSION,
    "brand": "HCodeXX",
    "build": BUILD,
    "initfile": INITFILE,
    "initdir": INITDIR,
    "pkgdir": PKGDIR,
    "projdir": PROJDIR,
}

# Prevents logging in the absence of logging configuration of the application
# that called this library.
logging.getLogger(__name__).addHandler(logging.NullHandler())
