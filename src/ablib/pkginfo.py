"""Can be used as a store for holding package information."""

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

    Both are paths; the source is relative to the working directory.

    The source is the complete path of the data file; the destination subpath
    is relative within the package.

    Given ``data_map`` is a dictionary like {root: [manifest-lines]}. The root
    can also be a tuple of (path, subdir). If subdir is empty or isn't given, no
    sub directory is used. If you give a value to the ``subdir`` function
    argument it is used as default. The manifest-lines have to follow the same
    rules as lines in a MANIFEST.IN.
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

    The source is the complete path of the data file; the destination subpath
    is relative within the package.

    Given ``data_map`` is a dictionary like {root: [pattern]}. The root can also
    be a tuple of (path, subdir). If subdir is empty or isn't given, no sub
    directory is used. If you give a value to the ``subdir`` function argument
    it is used as default. As with :func:`glob.glob`, wildcards don't match
    hidden names (starting with a dot); the source paths are absolute.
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
    def __new__(cls, datestr: str) -> Self:
        """Store the package date info.

        It takes a date string in form of 'YYYY-MM-DD'.
        """
        return super().__new__(cls, *map(int, datestr.split("-")))
