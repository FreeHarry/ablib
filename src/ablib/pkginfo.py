# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Can be used as a store for holding package information.
"""

import collections
import datetime
import glob
import os
import re

from setuptools.command.egg_info import FileList

from ablib import etc

# Regex pattern for version string validation and parsing
VERSION_PATTERN = r"""
    ^
    (?P<release>[0-9]+(?:\.[0-9]+)*)                  # release segment
    (?:  (?P<pre>(?:a|b|rc))(?P<pre_num>[0-9]+))?     # pre release
    (?:\.(?P<post>post)(?P<post_num>[0-9]+))?         # post release
    (?:\.(?P<dev>dev)(?P<dev_num>[0-9]+))?            # dev release
    $
"""

# The tuple definition for the version info
_Version = collections.namedtuple(
    "_Version",
    ["release", "dev", "pre", "post"],
)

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


class InvalidVersion(ValueError):
    """
    See PEP 440 for a valid version specification.
    """


class Version(etc.Comparable):
    _find_version_regex = re.compile(VERSION_PATTERN, flags=re.VERBOSE)

    def __init__(self, version):
        """
        Stores the package version info.

        The given version identifiers MUST comply with the following scheme.
        Otherwise if will raise an InvalidVersion error.
        N(.N)*[{a|b|rc}N][.postN][.devN]

        This is a little reduced identifier compared to the legacy one
        found in PEP 440 (https://www.python.org/dev/peps/pep-0440).
        But it is completely sufficient for my own purpose.
        """
        self.version = version

    # ========== #

    def __str__(self):
        return self._version

    def __repr__(self):
        return "<Version({!r})>".format(str(self))

    # ========== #

    def _cmpkey(self):
        """Comparable key; used in ablib.etc.Comparable"""
        return self._cmp_key

    def _build_cmpkey(self, release, pre, post, dev):
        """Build a key for sorting or comparing versions with each others"""
        # Remove trailing zeros from the release specification
        while len(release) > 1:
            if release[-1] == 0:
                release = release[:-1]
            else:
                break

        # Build infinity value for later use
        infinity = float("inf")

        # Sort pre releases before all other releases
        if pre[0] is None:
            if post is None and dev is not None:
                # Prioritize development releases if they have no pre/post part
                pre = (-infinity, 0)
            else:
                pre = (infinity, 0)
        else:
            # For clearer comparison convert a/b/rc to a number
            pre = (sum(ord(c) for c in pre[0]), pre[1])

        # Sort releases without post flag before those with one
        if post is None:
            post = -infinity

        # Sort releases without development flag after those with one
        if dev is None:
            dev = infinity

        return (release, pre, post, dev)

    # ========== #

    @property
    def version(self):
        """Property for getting the version info"""
        return self._version

    @version.setter
    def version(self, version):
        """
        Property for setting the version info.
        The given version identifiers MUST comply the scheme above.
        """
        # Validate and parse
        match = self._find_version_regex.search(version)
        if not match:
            raise InvalidVersion("Invalid version: '{}'".format(version))

        def numeric(value):
            if value is not None:
                return int(value)

        release = tuple(map(int, match.group("release").split(".")))
        pre = (match.group("pre"), numeric(match.group("pre_num")))
        post = numeric(match.group("post_num"))
        dev = numeric(match.group("dev_num"))

        # Build buffers
        self._version = version
        self._version_tuple = _Version(
            release=release,
            pre=pre,
            post=post,
            dev=dev,
        )
        self._cmp_key = self._build_cmpkey(release, pre, post, dev)

    @property
    def version_tuple(self):
        """Property for getting the version info as a tuple"""
        return self._version_tuple

    @property
    def is_pre(self):
        """
        Return True if this is a pre release. Note that development releases
        are also pre releases.
        """
        return (
            self._version_tuple.dev is not None
            or self._version_tuple.pre[0] is not None
        )

    @property
    def is_post(self):
        """Return True if this is a post release"""
        return self._version_tuple.post is not None

    @property
    def is_dev(self):
        """Return True if this is a development release"""
        return self._version_tuple.dev is not None


# ============================================================================ #


class Date(datetime.date):
    def __new__(cls, datestr):
        """
        Stores the package date info.

        It takes a date string in form of 'YYYY-MM-DD'.
        """
        return super().__new__(cls, *map(int, datestr.split("-")))
