"""Find package data files; handle versions and dates of packages."""

import datetime
import glob
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Self

# The versions are handled by 'packaging' (PEP 440); offered here for the
# applications, which compare their config versions.
from packaging.version import VERSION_PATTERN, InvalidVersion, Version
from setuptools.command.egg_info import FileList

from ablib.etc import StrPath

__all__ = [
    "VERSION_PATTERN",
    "Date",
    "InvalidVersion",
    "Version",
    "find_pkg_data_files",
    "find_pkg_data_files2",
]

# Package data map: {root or (root, subdir): [manifest lines or patterns]}
type DataMap = Mapping[StrPath | tuple[StrPath, StrPath | None], Iterable[str]]

# ============================================================================ #


def find_pkg_data_files(
    data_map: DataMap, subdir: StrPath = ""
) -> list[tuple[Path, Path]]:
    """Return the package data files as (source, destination subpath) tuples.

    The source is the root joined with the file path; the destination subpath is
    relative within the package.

    ``data_map`` is a dict like ``{root: [manifest-lines]}``, the lines
    following the rules of :code:`MANIFEST.in`. A root can also be a tuple of
    (path, subdir), where ``subdir`` is the directory within the package; the
    argument ``subdir`` applies to all roots without one.
    """
    cwd = Path.cwd()
    files = []
    try:
        for root, lines in data_map.items():
            _subdir = subdir
            if isinstance(root, tuple):
                root, _subdir = root
            os.chdir(cwd / root)

            filelist = FileList()
            for line in lines:
                cline = line.strip()
                if cline and not cline.startswith("#"):
                    filelist.process_template_line(cline)

            filelist.sort()
            filelist.remove_duplicates()
            for subroot in filelist.files:
                files.append(
                    (Path(root, subroot), Path(_subdir or "", subroot))
                )
    finally:
        os.chdir(cwd)
    return files


def find_pkg_data_files2(
    data_map: DataMap, subdir: StrPath = ""
) -> list[tuple[Path, Path]]:
    """Return the package data files as (source, destination subpath) tuples.

    The source is an absolute path; the destination subpath is relative within
    the package.

    ``data_map`` is a dict like ``{root: [pattern]}``. As with
    :func:`glob.glob`, wildcards don't match hidden names (starting with a dot).
    For the roots and ``subdir`` see :func:`find_pkg_data_files`.
    """
    files = []
    for root, patternlist in data_map.items():
        _subdir = subdir
        if isinstance(root, tuple):
            root, _subdir = root
        rootpath = Path(root).absolute()
        for pattern in patternlist:
            # Path.glob matches hidden names also by wildcards
            found = glob.glob(pattern, root_dir=rootpath, recursive=True)  # noqa: PTH207
            for subroot in map(Path, sorted(found)):
                files.append((rootpath / subroot, Path(_subdir or "", subroot)))
    return files


# ============================================================================ #


class Date(datetime.date):
    """Date that can be created from a string like "YYYY-MM-DD"."""

    def __new__(cls, datestr: str | int, *args: int) -> Self:
        """Accept the arguments of :class:`datetime.date`, too."""
        if isinstance(datestr, str):
            return super().__new__(cls, *map(int, datestr.split("-")))
        # Used by date itself, e.g. for arithmetic, today() and unpickling
        return super().__new__(cls, datestr, *args)
