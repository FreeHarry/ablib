# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Can be used as a store for holding package information.
"""

import datetime
import glob
import os

# The versions are handled by 'packaging' (PEP 440); offered here for the
# applications, which compare their config versions.
from packaging.version import VERSION_PATTERN, InvalidVersion, Version
from setuptools.command.egg_info import FileList

__all__ = [
    "VERSION_PATTERN",
    "Date",
    "InvalidVersion",
    "Version",
    "find_pkg_data_files",
    "find_pkg_data_files2",
]

# ============================================================================ #


def find_pkg_data_files(data_map, subdir=""):
    """
    Return the package data files as list of tuples where each of it contains
    the complete source path of the data file and the relative destination
    subpath within the package.

    Given ``data_map`` is a dictionary like {root: [manifest-lines]}. The root
    can also be a tuple of (path, subdir). If subdir is empty or isn't given, no
    sub directory is used. If you give a value to the ``subdir`` function
    argument it is used as default. The manifest-lines have to follow the same
    rules as lines in a MANIFEST.IN.
    """
    cwd = os.getcwd()
    files = []
    try:
        for root, lines in data_map.items():
            _subdir = subdir
            if isinstance(root, tuple):
                root, _subdir = root
            os.chdir(os.path.join(cwd, root))

            filelist = FileList()
            for line in lines:
                cline = line.strip()
                if cline and not cline.startswith("#"):
                    filelist.process_template_line(cline)

            filelist.sort()
            filelist.remove_duplicates()
            for subroot in filelist.files:
                abspath = os.path.join(root, subroot)
                if _subdir:
                    subroot = os.path.join(_subdir, subroot)
                files.append((abspath, subroot))
    finally:
        os.chdir(cwd)
    return files


def find_pkg_data_files2(data_map, subdir=""):
    """
    Return the package data files as list of tuples where each of it contains
    the complete source path of the data file and the relative destination
    subpath within the package.

    Given ``data_map`` is a dictionary like {root: [pattern]}. The root can also
    be a tuple of (path, subdir). If subdir is empty or isn't given, no sub
    directory is used. If you give a value to the ``subdir`` function argument
    it is used as default.
    """
    files = []
    for root, patternlist in data_map.items():
        _subdir = subdir
        if isinstance(root, tuple):
            root, _subdir = root
        root = os.path.abspath(root)
        for pattern in patternlist:
            for path in glob.glob(os.path.join(root, pattern), recursive=True):
                subroot = os.path.relpath(path, start=root)
                if _subdir:
                    subroot = os.path.join(_subdir, subroot)
                files.append((path, subroot))
    return files


# ============================================================================ #


class Date(datetime.date):
    def __new__(cls, datestr):
        """
        Stores the package date info.

        It takes a date string in form of 'YYYY-MM-DD'.
        """
        return super().__new__(cls, *map(int, datestr.split("-")))
