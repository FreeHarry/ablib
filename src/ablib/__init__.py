"""Package constants; 'pyproject.toml' is the single metadata source."""

import importlib.metadata
import logging
import tomllib
from pathlib import Path

PKGNAME = "ablib"
PROJDIR = Path(__file__).resolve().parent.parent.parent

# Without logging configuration of the app, the library stays silent.
logging.getLogger(__name__).addHandler(logging.NullHandler())

# ============================================================================ #
# Version


def read_version(projdir: Path) -> str:
    """Return the version from 'pyproject.toml' or the metadata.

    ``projdir`` lacks the file if the package is installed. Raise
    :exc:`LookupError` if neither source provides a version.
    """
    pyproject = projdir / "pyproject.toml"
    if pyproject.is_file(follow_symlinks=False):
        with pyproject.open("rb") as f:
            version = tomllib.load(f).get("project", {}).get("version")
        if version:
            return version
    try:
        version = importlib.metadata.version(PKGNAME)
    except importlib.metadata.PackageNotFoundError:
        version = None
    if not version:  # metadata can return `None` if ill-defined
        raise LookupError(f"No version found for {PKGNAME}.")
    return version


VERSION = read_version(PROJDIR)
