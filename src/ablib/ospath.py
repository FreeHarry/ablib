"""Some useful trimming and manipulating functions for operating system paths.
Furthermore it contains classes and functions for retrieving path information.
"""

import atexit
import contextlib
import fnmatch
import logging
import os
import re
import shutil
import stat
import subprocess
import sys
import webbrowser

import ablib.etc

logger = logging.getLogger(__name__)

IS_WIN32 = sys.platform == "win32"

# Wildcards of path patterns; brackets are no wildcards, they match literally
IS_WILDCARD = re.compile(r"[*?]")

# ============================================================================ #
# Various mixed functions


def samepath(path1, path2):
    """Compare two paths and return True they are equal, otherwise False"""
    return os.path.normcase(os.path.abspath(path1)) == os.path.normcase(
        os.path.abspath(path2)
    )


def trim_end(path):
    """Correct the end of the given path and returns it"""
    if path:
        if os.name == "nt":
            path = path.rstrip(r"\/")
            if path.endswith(":"):
                path += os.sep
        elif not path:
            path = path.rstrip(os.sep) or os.sep
    return path


def trimname(name, maxlen=260, side="L", ellipsis="..."):
    """Return the name trimmed to given max length.
    name = name string
    maxlen = the maximal length
    side = the trimming side (R=right, C=center, L=left)
    ellipsis = the alternative chars for the trimmed part of the name
    """
    if len(name) <= maxlen:
        return name
    elif len(ellipsis) >= maxlen:
        return ellipsis[:maxlen]

    width = maxlen - len(ellipsis)
    side = side.upper()
    if side == "R":
        suffix, prefix = "", name[-width:]
    elif side == "C":
        suffix = name[: width // 2]
        prefix = name[-(width - len(suffix)) :]
    elif side == "L":
        suffix, prefix = name[:width], ""

    return f"{suffix}{ellipsis}{prefix}"


def trimpath(path, maxlen=50, sep=os.sep):
    """Return the path trimmed to given max length. The trimming is done after
    the drive (if exist) of the path and will be indicated with ellipsis. Note,
    the drive is always kept!
    path = the pathname string
    maxlen = the maximal length
    sep = a path separator
    """
    if len(path) > maxlen:
        drive, path = os.path.splitdrive(path)
        name = trimname(path, maxlen=maxlen - len(drive) - len(sep), side="R")
        return f"{drive}{sep}{name}"
    return path


def validpath(name, *dirs):
    """Validate the given name. If the name exist return it unchanged. Otherwise
    try to combine the name successive with the given directories and return
    the first valid path combination. If all failed return None.
    """
    if os.path.exists(name):
        return name
    elif not os.path.isabs(name):
        for d in dirs:
            validpath = os.path.join(d, name)
            if os.path.exists(validpath):
                return validpath
    return None


def splitdir(path, dirpattern, tolerant=True):
    """Split ``path`` at ``dirpattern``; return a tuple of head and tail.

    ``dirpattern`` can be a string or a regular expression object.
    Start searching from right side it will be split at the first matching
    directory. If ``tolerant`` is True splitting is allowed at dirpattern that
    doesn't represent the complete directory name.
    """
    isregex = isinstance(dirpattern, RE_TYPE)
    head = path
    tolerant_splits = []
    while head:
        head, tail = os.path.split(head)
        if not tail:
            break

        result = None
        if isregex:
            match = dirpattern.search(tail)
            if match:
                result = match.group()
        else:
            if dirpattern in tail:
                result = dirpattern

        if result is not None:
            subpath = os.path.relpath(path, head)
            if subpath == ".":
                # Probably meant '='; kept, as fixing it changes the results
                subpath == ""  # noqa: B015
            if result == tail:
                return head, subpath
            elif tolerant:
                tolerant_splits.append((head, subpath))

    if tolerant_splits:
        return tolerant_splits[0]
    else:
        return path, ""


def copyfile(src, dst, copy_func=shutil.copy2):
    """Copy a file only if mtimes or sizes are different"""
    try:
        st_src = os.stat(src)
        st_dst = os.stat(dst)
        if (st_src.st_mtime, st_src.st_size) == (
            st_dst.st_mtime,
            st_dst.st_size,
        ):
            return
    except OSError:
        pass
    copy_func(src, dst)


def expand(path):
    """Expand user and variables within the given path and return it"""
    return os.path.expanduser(os.path.expandvars(path))


def fnform(name, mode, dstdir="", repl=None):
    """Form a filename in relation to a second filename and/or directory
    name = filename
    mode = 0 => dstdir + basename of name
           1 => dstdir + name without drive
           2 => dstdir + name
           string => if mode is a path, the name is relative to it
    dstdir = destination directory
    repl = a tuple of (old, new); replace old with new in the given name,
           before joining it with dstdir
    """
    if mode == 0:
        name = os.path.basename(name)
    elif mode == 1:
        name = os.path.splitdrive(name)[1]
    elif mode == 2:
        pass
    elif isinstance(mode, str):  # mode is a path!
        # Try to make name relative to mode
        if os.path.normcase(name).startswith(os.path.normcase(mode)):
            name = os.path.relpath(name, mode)
    else:
        raise ValueError("mode must be 0, 1, 2 or a pathstring")
    if repl:
        name = name.replace(*repl)
    name = name.strip("\\/") if os.name == "nt" else name.strip(os.sep)
    return os.path.join(dstdir, name)


def startfile(path, open_with_fallback=False):
    """Start a file system-independent with its associated application.
    open_with_fallback = if True and no application is associated on windows,
                         the 'Open with' dialog is shown instead of raising
                         an OSError
    """
    # The system's file openers are started with the path as single argument
    if os.name == "nt":
        try:
            os.startfile(path)  # noqa: S606
        except OSError:
            if not open_with_fallback:
                raise
            subprocess.Popen(  # noqa: S603
                ["rundll32.exe", "shell32.dll,OpenAs_RunDLL", path]  # noqa: S607
            )
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])  # noqa: S603, S607
    else:
        subprocess.Popen(["xdg-open", path])  # noqa: S603, S607


def open_in_file_manager(path):
    """Open the dir in the file manager; for a file its dir is opened and the
    file is selected (windows only)"""
    # The path is quoted by list2cmdline
    if IS_WIN32:
        if os.path.isdir(path):
            subprocess.Popen(  # noqa: S603
                "explorer.exe /E, " + subprocess.list2cmdline([path])
            )
        elif os.path.isfile(path):
            subprocess.Popen(  # noqa: S603
                "explorer.exe /E, /select, " + subprocess.list2cmdline([path])
            )
    elif os.path.isdir(path):
        startfile(path)
    elif os.path.isfile(path):
        startfile(os.path.dirname(path))


def can_trash():
    """Return True if trash() moves the paths to the trash (posix: 'gio')"""
    return IS_WIN32 or bool(shutil.which("gio"))


def trash(paths, allowundo=True):
    """Delete the paths without asking: move them to the recycle bin/trash, if
    allowundo is True and can_trash() is True, otherwise delete them
    permanently. Returns a list of error messages.
    paths = list of paths
    allowundo = if True, move the paths to the recycle bin/trash
    """
    if not paths:
        return []
    if IS_WIN32:
        # Lazy: winnt imports ospath and needs pywin32
        from ablib import winnt  # noqa: PLC0415

        code, _aborted = winnt.del2recycler(
            *paths, allowundo=allowundo, silent=True
        )
        if code:
            msg = ablib.etc._("Deleting failed (error code {code})")
            return [msg.format(code=code)]
        return []

    errors = []
    if allowundo and can_trash():
        # The paths follow '--', so they are never taken as options
        result = subprocess.run(  # noqa: S603
            ["gio", "trash", "--", *paths],  # noqa: S607
            capture_output=True,
            text=True,
        )
        if result.returncode:
            errors.append(result.stderr.strip())
        return errors
    for path in paths:
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        except OSError as err:
            errors.append(str(err))
    return errors


# ============================================================================ #
# Windows links (*.lnk)

LINK_EXT = ".lnk"


def is_link(path):
    """Return True if the path is a windows link (*.lnk)"""
    return IS_WIN32 and path.lower().endswith(LINK_EXT)


def strip_link_ext(name):
    """Return the name without the extension, if it is a windows link"""
    return name[: -len(LINK_EXT)] if is_link(name) else name


def open_default_webbrowser(url):
    """Try to open an url in the default system webbrowser."""
    if os.name == "nt":
        # On windows we prioritize ``os.startfile`` directly. Opening via the
        # webbrowser module can slow down the process if there are many lazy
        # network paths included in os.environ["Path"]. That is because of the
        # design of shutil.which() that is called in the webbrowser module.
        try:
            os.startfile(url)  # noqa: S606 - opens the url as document
        except OSError:
            # In case of errors, e.g. no application is associated or found, we
            # use the webbrowser module as second step.
            webbrowser.open_new_tab(url)
    else:
        webbrowser.open_new_tab(url)


# The started program as absolute path; the application may change its working
# directory later
_ARGV0 = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else ""


def restart_app(args=None):
    """Restart the application. Call it at the end, after the gui main loop has
    ended and all resources are released (e.g. a wx.SingleInstanceChecker). It
    doesn't return.

    The exit functions (atexit) run before, so e.g. the options are saved
    before the restarted application reads them. A calling shell waits until
    the restarted application is closed, so its prompt appears afterwards: on
    Linux and macOS the process is replaced (same process id); on Windows the
    restarted application runs as child process, which is waited for (the old
    process stays without windows until then).
    args = the command line; None: the current program without arguments
    """
    if args is None:
        args = [sys.executable]
        if not hasattr(sys, "frozen"):
            args.append(_ARGV0)  # if not frozen with cx_freeze
    atexit._run_exitfuncs()  # they wouldn't run with 'execv' or too late
    for stream in (sys.stdout, sys.stderr):
        # e.g. None (no console), closed or a redirection
        with contextlib.suppress(AttributeError, OSError, ValueError):
            stream.flush()
    # The command line is the caller's or the current program's own
    if os.name == "nt":
        # 'execv' isn't a replacement on Windows, but a new process
        os._exit(subprocess.call(args))  # noqa: S603
    os.execv(args[0], args)  # noqa: S606


# ============================================================================ #
# Default application directories


def _xdg_config_home():
    """Return the xdg dir of the user configuration"""
    return os.getenv("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def _get_xdg_user_dirs():
    """Return a dict of the xdg user dirs like {'DESKTOP': path, ...}"""
    home = os.path.expanduser("~")
    dirs = {"DESKTOP": os.path.join(home, "Desktop")}
    try:
        fname = os.path.join(_xdg_config_home(), "user-dirs.dirs")
        with open(fname, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("XDG_") and "=" in line:
                    key, value = line.split("=", 1)
                    value = value.strip('"').replace("$HOME", home)
                    dirs[key[4:].replace("_DIR", "")] = value
    except OSError:
        pass
    return dirs


def user_config_dir(appname=None, brand=None, move=False):
    """Return the user configuration directory for the appname and brand.

    If move is True and appname and brand are given it will try to move
    a possible existing application folder into its brand folder.
    """
    if sys.platform.startswith("linux"):
        root = _xdg_config_home()
    elif sys.platform.startswith("darwin"):
        root = os.path.expanduser("~/Library/Preferences")
    else:
        root = os.getenv("APPDATA") or os.path.expanduser("~")

    comps = [root]
    if brand:
        comps.append(brand)
    if appname:
        comps.append(appname)
        if brand and move:
            without_brand = os.path.join(*([root, appname]))
            with_brand = os.path.join(*comps)
            if os.path.exists(without_brand) and not os.path.exists(with_brand):
                shutil.move(without_brand, with_brand)
                logger.info(
                    "User-config-dir moved from '%s' to '%s'",
                    without_brand,
                    with_brand,
                )

    return os.path.join(*comps)


def site_config_dir(appname=None, brand=None):
    """Return the site configuration directory dependent to the given appname
    and brand.
    """
    if sys.platform.startswith("linux"):
        root = os.path.expanduser("/etc/xdg")
    elif sys.platform.startswith("darwin"):
        root = os.path.expanduser("/Library/Preferences'")
    else:
        root = os.getenv("PROGRAMDATA") or os.path.expanduser(r"~\ProgramData")

    comps = [root]
    if brand:
        comps.append(brand)
    if appname:
        comps.append(appname)

    return os.path.join(*comps)


# ============================================================================ #
# Drives and special folders

# Drive kinds
DRIVE_UNKNOWN = "unknown"
DRIVE_FLOPPY = "floppy"
DRIVE_REMOVABLE = "removable"
DRIVE_FIXED = "fixed"
DRIVE_REMOTE = "remote"
DRIVE_CDROM = "cdrom"

# File systems of remote and optical drives (posix)
_REMOTE_FS = ("nfs", "nfs4", "cifs", "smbfs", "smb3", "fuse.sshfs", "afpfs")
_CDROM_FS = ("iso9660", "udf")


def get_drives():
    """Return a list of (path, kind) tuples of all drives (windows) or of the
    root, home and mount points of removable and remote drives (posix).
    kind = one of the DRIVE_* constants
    """
    if IS_WIN32:
        # Lazy: winnt imports ospath and needs pywin32
        from ablib import winnt  # noqa: PLC0415

        return winnt.get_drives()

    drives = [("/", DRIVE_FIXED), (os.path.expanduser("~"), DRIVE_FIXED)]
    try:
        with open("/proc/mounts", encoding="utf-8") as fobj:
            mounts = [line.split()[1:3] for line in fobj if line.strip()]
    except OSError:
        mounts = []
        if os.path.isdir("/Volumes"):  # macOS
            for name in sorted(os.listdir("/Volumes")):
                mounts.append([os.path.join("/Volumes", name), ""])

    for mountpoint, fstype in mounts:
        mountpoint = mountpoint.replace("\\040", " ")
        if mountpoint.startswith(
            ("/media/", "/run/media/", "/mnt/", "/Volumes/")
        ):
            if fstype in _REMOTE_FS:
                kind = DRIVE_REMOTE
            elif fstype in _CDROM_FS:
                kind = DRIVE_CDROM
            else:
                kind = DRIVE_REMOVABLE
            drives.append((mountpoint, kind))
        elif fstype in _REMOTE_FS:
            drives.append((mountpoint, DRIVE_REMOTE))
    return drives


def get_volume_name(path):
    """Return the volume name of the drive (windows) or the base name"""
    if IS_WIN32:
        # Lazy: winnt imports ospath and needs pywin32
        from ablib import winnt  # noqa: PLC0415

        return winnt.get_volume_name(path)
    return os.path.basename(path.rstrip(os.sep)) or os.sep


def get_special_folders():
    """Return a list of (name, path) tuples of the existing special folders"""
    if IS_WIN32:
        # Lazy: winnt imports ospath and needs pywin32
        from ablib import winnt  # noqa: PLC0415

        return winnt.get_special_folders()

    _ = ablib.etc._
    xdg = _get_xdg_user_dirs()
    candidates = [
        (_("Home"), os.path.expanduser("~")),
        (_("Desktop"), xdg.get("DESKTOP")),
        (_("Documents"), xdg.get("DOCUMENTS")),
        (_("Downloads"), xdg.get("DOWNLOAD")),
        (_("Pictures"), xdg.get("PICTURES")),
        (_("Application data"), _xdg_config_home()),
        # Only listed as folder to show, never written to
        (_("Temporary directory"), os.environ.get("TMPDIR") or "/tmp"),  # noqa: S108
    ]
    return [
        (name, path)
        for name, path in candidates
        if path and os.path.isdir(path)
    ]


# ============================================================================ #
# Size formatting functions

# Decimal size units (SI)
SIZE_UNITS = {"B": 1, "KB": 10**3, "MB": 10**6, "GB": 10**9, "TB": 10**12}


def __getfilesize(path_or_int):
    """Return usable size
    path_or_int = file or filesize
    """
    if isinstance(path_or_int, str):
        try:
            if os.path.isfile(path_or_int):
                return os.path.getsize(path_or_int)
            else:
                return Info(path_or_int).size
        except Exception:
            return 0
    else:
        return path_or_int


def _format_size(path_or_int, unit, precision=0):
    """Return size as string in the given unit (a key of SIZE_UNITS). A size
    between 0 and 1 unit shows at least the smallest value of the precision.
    path_or_int = file or filesize
    precision = a number indicating how many digits should be displayed
    """
    size = __getfilesize(path_or_int) / SIZE_UNITS[unit]
    if 0 < size < 1:
        size = max(size, 10**-precision)
    return "{:.{}f} {}".format(size, precision, unit)


def b(path_or_int):
    """Return size as bytes string (B)
    path_or_int = file or filesize
    """
    return f"{__getfilesize(path_or_int)} B"


def kb(path_or_int, precision=0):
    """Return size as kilo bytes string (KB), see _format_size"""
    return _format_size(path_or_int, "KB", precision)


def mb(path_or_int, precision=0):
    """Return size as mega bytes string (MB), see _format_size"""
    return _format_size(path_or_int, "MB", precision)


def gb(path_or_int, precision=0):
    """Return size as giga bytes string (GB), see _format_size"""
    return _format_size(path_or_int, "GB", precision)


def tb(path_or_int, precision=0):
    """Return size as tera bytes string (TB), see _format_size"""
    return _format_size(path_or_int, "TB", precision)


def ab(path_or_int, with_bytes=False):
    """Return size as string in auto format B, KB, MB, GB, TB
    path_or_int = file or filesize
    with_bytes = if True show the bytes value additional
    """
    size = __getfilesize(path_or_int)
    if size >= SIZE_UNITS["TB"]:
        value = tb(size, 2)
    elif size >= SIZE_UNITS["GB"]:
        value = gb(size, 1)
    elif size >= SIZE_UNITS["MB"]:
        value = mb(size)
    elif size >= SIZE_UNITS["KB"]:
        value = kb(size)
    else:
        return b(size)
    if with_bytes:
        return f"{value} ({b(size)})"
    return value


# ============================================================================ #
# Filter functions


def get_optimize_filterstr(filterstr):
    """Return the filter string for fnmatch: a string without wildcards (*, ?)
    is enclosed in '*', so that it matches as substring.
    """
    if filterstr and not IS_WILDCARD.search(filterstr):
        return f"*{filterstr}*"
    return filterstr


def _escape_brackets(pattern):
    """Escape the brackets of a fnmatch pattern, so they match literally"""
    return re.sub(r"[][]", lambda m: f"[{m[0]}]", pattern)


def get_filter2pattern(pattern):
    """Returns a Filter() object from a filter pattern string.
    pattern = the filter pattern string; an empty string matches all

    File filter pattern conditions:
    - A filter accepts wildcards (*, ?).
    - A filter is matched against the whole path.
    - A bang (!) before an filter switch them to an excluding filter.
    - Multiple filters can separated with an vertical bar (|).
    - Environment variables are expanded.
    - Excluding filters operates always after including filters.

    Examples:
    - *.py|*.txt
    - *.py|*.txt|!*config*
    - !*.pyc
    """
    pattern = expand(pattern)

    # Separate include and exclude path filters
    include, exclude = [], []
    for f in pattern.split("|"):
        if f:
            if f.startswith("!"):
                exclude.append(f[1:])
            else:
                include.append(f)

    return Filter(include or True, exclude)


def get_dirs2pattern(pattern, normalize=False):
    """Returns all directory paths to a glob-style path pattern.
    pattern = the shell-style path pattern; wildcards (*, ?) accepted,
              brackets match literally (e.g. a directory named '[old]')
    normalize = if True normalize the dirnames

    Examples:
    - c:/mydir/*
    - c:/*/*/mydir
    - c:/*/*dir2*/mydir
    """
    if normalize:
        pattern = os.path.normpath(pattern)

    def __search(pattern):
        if not IS_WILDCARD.search(pattern):
            return (os.path.exists(pattern) and [pattern]) or []

        dname, base = os.path.split(pattern)
        if not dname:
            parents = [os.curdir]
        elif dname != pattern and IS_WILDCARD.search(dname):
            parents = __search(dname)
        else:
            parents = [dname]

        children = []
        for parent in parents:
            if not os.path.isdir(parent):
                continue
            try:
                with os.scandir(parent) as scanit:
                    siblings = [e.name for e in scanit if e.is_dir()]
            except OSError:
                siblings = []

            for sibling in fnmatch.filter(siblings, _escape_brackets(base)):
                child = os.path.join(parent, sibling)
                children.append(child)

        return children

    return __search(trim_end(expand(pattern)))


def get_info2pattern(pattern, normalize=False):
    """Search all paths recursive in roots from a given path pattern string and
    return a tuple like (a Info() object, is_excluded).
    pattern = the path pattern string
    normalize = if True normalize the pathnames

    Path pattern conditions:
    - Pattern with a leading '#' or ';' will be ignored.
    - Pattern starts with a bang (!) are excluded.
    - Pattern can be a directory pattern or a full file path.
    - Pattern ends with a '/**' or '\\**' do searching in subdirs.
    - Pattern can contain environment variables ($name, ${name} or %name%
      [windows]).
    - Pattern can have wildcards (*, ?); brackets match literally.
    - Excluding pattern operates always after including pattern.
    - After the path pattern one or more file filter pattern can be defined
      (see function get_filter2pattern() for more details).

    Examples:
    - c:\\mypath
    - c:\\mypath|*.html
    - c:\\mypath\\*
    - c:\\mypath\\**
    - c:\\mypath\\*|*.py|*.exe
    - c:\\mypath\\**|*.py|*.exe
    - !c:\\mypath\\*|*.py|*.exe
    - c:\\mypath\\*|!*.pyc
    - c:\\mypath\\*|*.py|!*config*|*.txt
    - !c:\\mypath\\*|*.py|!*.pyc|*.txt
    """
    sections = [*pattern.split("|", 1), ""]
    pattern = sections[0]
    pfilter = get_filter2pattern(sections[1])

    # Check pattern-excluding state
    exclude = pattern.startswith("!")
    if exclude:
        pattern = pattern[1:].strip()

    # Check if subdirs are included
    if os.name == "nt":
        pattern = pattern.replace("/", os.sep)
    subdir = pattern.endswith(os.sep + "**")
    if subdir:
        pattern = pattern.rstrip("*")

    # Search top roots
    if normalize:
        pattern = os.path.normpath(pattern)
    tops = get_dirs2pattern(pattern)

    return Info(*tops, fp=pfilter, dp="*", subdir=subdir), exclude


# ============================================================================ #
# Path filter and info classes

RE_TYPE = type(re.compile(""))


class Filter:
    def __init__(self, include, exclude=None):
        """Represents a path Filter object.
        include = Can be:
                  - None
                  - Boolean value
                  - Shell pattern string
                  - List of shell pattern strings
                  - Regular expression object
                  - List of regular expression objects
        exclude = same as include, but for excluding. The excluding filter
                  operates always after the including filter.
                  Default is None.
        """
        self.include = self.__compile_pattern(include)
        self.exclude = self.__compile_pattern(exclude)

        # IMPORTANT! Switch 'include' to True, if only 'exclude' was set
        if self.exclude and not self.include:
            self.include = True

    def __compile_pattern(self, pattern):
        """Compile a pattern"""
        if not pattern:
            return False
        elif isinstance(pattern, (RE_TYPE, bool)):
            return pattern
        elif isinstance(pattern, (list, tuple)):
            firstentry = pattern[0]
            if not all(isinstance(p, type(firstentry)) for p in pattern):
                raise ValueError("Mixed types in sequence are forbidden")
            elif isinstance(firstentry, str):
                pass
            else:
                raise ValueError("Wrong pattern type in sequence")
        elif isinstance(pattern, str):
            pattern = [pattern]
        else:
            raise ValueError("Wrong pattern type")

        # Check findall pattern
        if pattern == ["*"]:
            return True
        return re.compile("|".join(map(fnmatch.translate, pattern)), re.I)

    # ========== #

    def match(self, name):
        """Check name to filter"""
        if isinstance(self.include, bool):
            include_match = self.include
        else:
            include_match = bool(self.include.match(name))

        if not include_match:  # exclude operates always after include!
            return False

        if isinstance(self.exclude, bool):
            exclude_match = self.exclude
        else:
            exclude_match = bool(self.exclude.match(name))

        return include_match ^ exclude_match


class Entry:
    def __init__(self, path, typ=0, st=None, name=None):
        """Represents a path Entry object nearly identical to os.DirEntry.
        path = the path string
        typ = the path type > 0:file, 1:dir, 2:empty dir
        st = os.stat_result object
        name = the path basename
        """
        self.path = path
        self.typ = typ
        self.st = st or os.stat(path, follow_symlinks=False)
        self._name = name

    @property
    def name(self):
        return self._name or os.path.basename(self.path)

    def is_dir(self):
        return self.typ > 0

    def is_empty_dir(self):
        return self.typ == 2

    def is_file(self):
        return not self.typ

    def stat(self):
        return self.st


class Info:
    def __init__(
        self, *roots, fp="*", dp="*", subdir=True, match_whole_path=True
    ):
        """Represents a path Info object.
        roots = top roots; environment variables are allowed in paths
        fp = file pattern filter; an empty value means None
             Can be:
             - None
             - Boolean value
             - Shell pattern string
             - List of shell pattern strings
             - Regular expression object
             - List of regular expression objects
             - Instance of Filter() object.
        dp = same as fp, but for directories
        subdir = search through all founded sub-directories.
        match_whole_path = if it True match the whole paths against the filter,
                           otherwise match to the base name.
        """
        self.roots = [expand(r) for r in roots]
        self.file_filter = (isinstance(fp, Filter) and fp) or Filter(fp)
        self.dir_filter = (isinstance(dp, Filter) and dp) or Filter(dp)
        self.subdir = subdir
        self.match_whole_path = match_whole_path

        # It is always False at class initializing and always True after
        # calling self.update(). If one of the class property attribute
        # is calling, the buffers will be loaded first if it wasn't done before.
        self.buffers_loaded = False

    # ========== #

    def __iter__(self):
        """Iterate recursively through all the given roots. See self.walk"""
        return iter(self.walk())

    def __is_match(self, entry):
        """Check if the given entry is matched to the corresponding filter"""
        name = entry.name
        if self.match_whole_path:
            name = entry.path
        if entry.is_dir():
            return self.dir_filter.match(name)
        else:
            return self.file_filter.match(name)

    # ========== #

    def walk(self, onerror=None):
        """Walk recursively through all the given roots and yield Entry()
        objects.
        onerror = same meaning as in os.walk()
        """

        def scantree(parent, level=0):
            try:
                entries = os.scandir(parent.path)
            except OSError as err:
                if onerror:
                    onerror(err)
                return

            is_empty = bool(level)
            walk_subdirs = self.subdir or not level
            with entries as scanit:
                for os_dir_entry in scanit:
                    if is_empty:
                        is_empty = False
                        if self.__is_match(parent):
                            parent.typ = 1
                            yield parent  # non-empty dir

                    if not walk_subdirs:
                        return

                    try:
                        isfile = os_dir_entry.is_file(follow_symlinks=False)
                        st = os_dir_entry.stat(follow_symlinks=False)
                    except OSError as err:
                        if onerror is not None:
                            onerror(err)
                        continue

                    if isfile:
                        entry = Entry(
                            os_dir_entry.path,
                            typ=0,
                            st=st,
                            name=os_dir_entry.name,
                        )
                        if self.__is_match(entry):
                            yield entry  # file
                    elif not stat.S_ISLNK(st.st_mode):
                        entry = Entry(
                            os_dir_entry.path,
                            typ=1,
                            st=st,
                            name=os_dir_entry.name,
                        )
                        yield from scantree(entry, level + 1)

            if is_empty and self.__is_match(parent):
                parent.typ = 2  # correct typ to empty dir!
                yield parent  # empty dir

        # Walk through all given roots
        for root in self.roots:
            try:
                isfile = os.path.isfile(root)
                st = os.stat(root, follow_symlinks=False)
            except OSError as err:
                if onerror is not None:
                    onerror(err)
                continue

            if isfile:
                entry = Entry(root, typ=0, st=st, name=os.path.basename(root))
                if self.__is_match(entry):
                    yield entry  # file
            elif not stat.S_ISLNK(st.st_mode):
                root = trim_end(root)
                entry = Entry(root, typ=1, st=st, name=os.path.basename(root))
                yield from scantree(entry)

    def update(self):
        """Update all class buffers and return the class itself"""
        self._emptydirs = {}
        self._dirs = {}
        self._files = {}
        self._errors = {}
        self._size = 0

        def onerror(err):
            self._errors[err.filename] = err

        for entry in self.walk(onerror=onerror):
            if entry.is_dir():
                self._dirs[entry.path] = entry
                if entry.is_empty_dir():
                    self._emptydirs[entry.path] = entry
            else:
                self._files[entry.path] = entry
                self._size += entry.st.st_size

        self.buffers_loaded = True
        return self

    @property
    def emptydirs(self):
        """Return the emptydir buffer => dict(path, Entry(), ..)"""
        if not self.buffers_loaded:
            self.update()
        return self._emptydirs

    @property
    def dirs(self):
        """Return the dirs buffer => dict(path, Entry(), ..)"""
        if not self.buffers_loaded:
            self.update()
        return self._dirs

    @property
    def files(self):
        """Return the files buffer => dict(path, Entry(), ..)"""
        if not self.buffers_loaded:
            self.update()
        return self._files

    @property
    def errors(self):
        """Return the errors buffer => dict(path, error, ..)"""
        if not self.buffers_loaded:
            self.update()
        return self._errors

    @property
    def size(self):
        """Return the whole size"""
        if not self.buffers_loaded:
            self.update()
        return self._size


# ============================================================================ #


class FileCache:
    def __init__(self, cachedir, auto_create=True):
        """Represent a file cache.

        It helps to open network files faster by using cached files on a local
        directory. You can also check if a file is modified and has to be
        reloaded.
        cachedir = the cache directory on a local root
        auto_create = it True automatically create the cache dir if it
                      doesn't exist
        """
        self.cachedir = cachedir
        self.auto_create = auto_create

        self.file_stats = {}

    def __file_stat(self, path):
        """Return a tuple of mtime and size of the path, or None if invalid."""
        if not path:
            return
        try:
            st = os.stat(path)
            return (st.st_mtime, st.st_size)
        except OSError:
            pass

    def __build_cached_path(self, path):
        """Build and return the cached path relating to the given ``path``"""
        return ablib.etc.insert_hash(
            os.path.join(self.cachedir, os.path.basename(path)),
            index=".",
            inp=path,
        )

    def modified(self, *paths):
        """Return True if one of the configfile ``paths`` is new or modified.

        Non-existing files are treated as False.
        """
        for path in paths:
            try:
                curstat = self.__file_stat(path)
                if not curstat:
                    continue
                laststat = self.file_stats.get(os.path.normcase(path))
                if curstat != laststat:
                    logger.debug("Modified file cache: %s", path)
                    return True
            except OSError:
                pass
        return False

    def add(self, path):
        """Add the given ``path`` to the cache directory if one is defined and
        update the internal file state cache. OSErrors are silently ignored.
        """
        src = path
        try:
            src_stat = self.__file_stat(src)
            if not src_stat:
                return

            self.file_stats[os.path.normcase(src)] = src_stat
            if not self.cachedir:
                return

            if self.auto_create and not os.path.exists(self.cachedir):
                os.makedirs(self.cachedir)

            dst = self.__build_cached_path(src)
            dst_stat = self.__file_stat(dst)
            if dst_stat and src_stat == dst_stat:
                return

            shutil.copy2(src, dst)
            logger.debug("Add to file cache: %s", src)
        except OSError:
            pass

    def get(self, path):
        """Return the given ``path`` from cache if possible. Otherwise the path
        itself is returned.
        """
        if not path or not self.cachedir:
            return path
        cachepath = self.__build_cached_path(path)
        if os.path.exists(cachepath):
            return cachepath
        return path

    def reset_file_stat(self, path):
        """Reset the stored last file state of the given ``path``."""
        self.file_stats.pop(os.path.normcase(path), None)
