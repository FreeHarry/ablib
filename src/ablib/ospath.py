"""Trim and manipulate operating system paths and retrieve path information."""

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
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path
from typing import NoReturn, Self

import ablib.etc
from ablib.etc import StrPath, _  # init gettext translation

logger = logging.getLogger(__name__)

IS_WIN32 = sys.platform == "win32"

# Wildcards of path patterns; brackets are no wildcards, they match literally
IS_WILDCARD = re.compile(r"[*?]")

RE_TYPE = re.Pattern

# Filter patterns, see `Filter`
type FilterPattern = bool | str | re.Pattern[str] | Sequence[str] | None

# ============================================================================ #
# Various mixed functions


def _expand_text(text: str) -> str:
    """Expand variables and a leading ``~`` in a text, e.g. a filter."""
    # Filters are no paths, so pathlib would mangle their separators
    return os.path.expanduser(os.path.expandvars(text))  # noqa: PTH111


def trimname(
    name: str, maxlen: int = 260, side: str = "L", ellipsis: str = "..."
) -> str:
    """Return the name trimmed to a maximum length.

    :param name: Name to trim.
    :param maxlen: Maximum length, including the ellipsis.
    :param side: Part to keep: L=start, R=end, C=both ends.
    :param ellipsis: Replacement for the trimmed part of the name.
    :raises ValueError: If ``side`` is invalid.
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
    else:
        raise ValueError(f"Invalid side: {side!r}")

    return f"{suffix}{ellipsis}{prefix}"


def trimpath(path: StrPath, maxlen: int = 50, sep: str = os.sep) -> str:
    """Return the path trimmed to a maximum length.

    The trimming starts after the drive, which is always kept, and is marked
    with an ellipsis. ``sep`` is the path separator.
    """
    path = os.fspath(path)
    if len(path) > maxlen:
        drive, path = os.path.splitdrive(path)
        name = trimname(path, maxlen=maxlen - len(drive) - len(sep), side="R")
        return f"{drive}{sep}{name}"
    return path


def validpath(name: StrPath, *dirs: StrPath) -> Path | None:
    """Return the name, or its first existing join with one of the dirs.

    An existing name is returned unchanged; `None` if all combinations fail.
    """
    path = Path(name)
    if path.exists():
        return path
    elif not path.is_absolute():
        for d in dirs:
            candidate = Path(d, path)
            if candidate.exists():
                return candidate
    return None


def splitdir(
    path: StrPath, dirpattern: str | re.Pattern[str], tolerant: bool = True
) -> tuple[Path, Path | None]:
    """Split ``path`` at ``dirpattern``; return a tuple of head and tail.

    Searching from the right, the path is split before the first matching
    directory; the tail starts with it. If ``tolerant`` is `True`, the pattern
    may match only a part of the directory name. Without a match, the tail is
    `None`.
    """
    path = Path(path)
    parts = path.parts
    first = 1 if path.anchor else 0  # the root is never a directory name
    tolerant_split = None
    for i in range(len(parts) - 1, first - 1, -1):
        name = parts[i]
        if isinstance(dirpattern, re.Pattern):
            match = dirpattern.search(name)
            result = match.group() if match else None
        else:
            result = dirpattern if dirpattern in name else None

        if result is None:
            continue
        split = Path(*parts[:i]), Path(*parts[i:])
        if result == name:
            return split
        elif tolerant and tolerant_split is None:
            tolerant_split = split

    return tolerant_split or (path, None)


def copyfile(
    src: StrPath,
    dst: StrPath,
    copy_func: Callable[[StrPath, StrPath], object] = shutil.copy2,
) -> None:
    """Copy a file unless the target has the same mtime and size."""
    try:
        st_src = Path(src).stat()
        st_dst = Path(dst).stat()
        if (st_src.st_mtime, st_src.st_size) == (
            st_dst.st_mtime,
            st_dst.st_size,
        ):
            return
    except OSError:
        pass
    copy_func(src, dst)


def expand(path: StrPath) -> Path:
    """Return the path with variables and the user's home expanded.

    An empty path results in ``Path(".")``, as with ``Path("")``.
    """
    return Path(_expand_text(os.fspath(path)))


def fnform(
    name: StrPath,
    mode: int | StrPath,
    dstdir: StrPath = "",
    repl: tuple[str, str] | None = None,
) -> Path:
    """Form a filename in relation to a second filename and/or directory.

    :param name: Filename.
    :param mode: 0 = ``dstdir`` + basename of ``name``; 1 = ``dstdir`` +
        ``name`` without drive; 2 = ``dstdir`` + ``name``; a path = ``dstdir`` +
        ``name`` relative to it.
    :param dstdir: Destination directory.
    :param repl: Tuple of (old, new); replaces old with new in the name before
        joining it with ``dstdir``.
    :raises ValueError: If ``mode`` is not 0, 1, 2 or a path.
    """
    name = os.fspath(name)
    if isinstance(mode, (str, os.PathLike)):
        # Only a name inside mode becomes relative; on Windows ignoring case
        with contextlib.suppress(ValueError):
            name = str(Path(name).relative_to(mode))
    elif mode == 0:
        name = Path(name).name
    elif mode == 1:
        name = name[len(Path(name).drive) :]
    elif mode != 2:
        raise ValueError("mode must be 0, 1, 2 or a path")
    if repl:
        name = name.replace(*repl)
    name = name.strip("\\/") if os.name == "nt" else name.strip(os.sep)
    return Path(dstdir, name)


def _start(command: str | list[str]) -> None:
    """Start a program of the system without waiting for it."""
    # Only the openers below, with the path as single argument
    subprocess.Popen(command)  # noqa: S603


def startfile(path: StrPath, open_with_fallback: bool = False) -> None:
    """Start a file with its associated application, on any system.

    On Windows, ``open_with_fallback`` shows the "Open with" dialog instead of
    raising an :exc:`OSError` if no application is associated.
    """
    path = os.fspath(path)
    if os.name == "nt":
        try:
            # Opens the path with the user's own application
            os.startfile(path)  # noqa: S606
        except OSError:
            if not open_with_fallback:
                raise
            _start(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", path])
    elif sys.platform == "darwin":
        _start(["open", path])
    else:
        _start(["xdg-open", path])


def open_in_file_manager(path: StrPath) -> None:
    """Open the dir in the file manager; for a file, open its dir.

    On Windows the file is also selected.
    """
    path = Path(path)
    # The path is quoted by list2cmdline
    if IS_WIN32:
        if path.is_dir():
            _start("explorer.exe /E, " + subprocess.list2cmdline([str(path)]))
        elif path.is_file():
            _start(
                "explorer.exe /E, /select, "
                + subprocess.list2cmdline([str(path)])
            )
    elif path.is_dir():
        startfile(path)
    elif path.is_file():
        startfile(path.parent)


def can_trash() -> bool:
    """Return `True` if :func:`trash` can move paths to the trash.

    On POSIX it needs the command :code:`gio`.
    """
    return IS_WIN32 or bool(shutil.which("gio"))


def trash(paths: Iterable[StrPath], allowundo: bool = True) -> list[str]:
    """Delete the paths without asking; return a list of error messages.

    They go to the recycle bin/trash if ``allowundo`` and :func:`can_trash` are
    `True`; otherwise they are deleted permanently.
    """
    paths = [os.fspath(p) for p in paths]
    if not paths:
        return []
    if IS_WIN32:
        # Lazy: winnt imports ospath and needs pywin32
        from ablib import winnt  # noqa: PLC0415

        # Not None: paths aren't empty
        code, _aborted = winnt.del2recycler(
            *paths, allowundo=allowundo, silent=True
        ) or (0, False)
        if code:
            msg = ablib.etc._("Deleting failed (error code {code})")
            return [msg.format(code=code)]
        return []

    errors = []
    if allowundo and can_trash():
        # The paths follow '--', so they are never taken as options
        command = ["gio", "trash", "--", *paths]
        result = subprocess.run(  # noqa: S603
            command, capture_output=True, text=True
        )
        if result.returncode:
            errors.append(result.stderr.strip())
        return errors
    for path in map(Path, paths):
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as err:
            errors.append(str(err))
    return errors


# ============================================================================ #
# Windows links (*.lnk)

LINK_EXT = ".lnk"


def is_link(path: StrPath) -> bool:
    """Return `True` if the path is a Windows link (``*.lnk``)."""
    return IS_WIN32 and os.fspath(path).lower().endswith(LINK_EXT)


def strip_link_ext(name: StrPath) -> str:
    """Return the name, for a Windows link without its extension."""
    name = os.fspath(name)
    return name[: -len(LINK_EXT)] if is_link(name) else name


def open_default_webbrowser(url: str) -> None:
    """Try to open a URL in the default web browser of the system."""
    if os.name == "nt":
        # On windows we prioritize ``os.startfile`` directly. Opening via the
        # webbrowser module can slow down the process if there are many lazy
        # network paths included in os.environ["Path"]. That is because of the
        # design of shutil.which() that is called in the webbrowser module.
        try:
            startfile(url)
        except OSError:
            # In case of errors, e.g. no application is associated or found, we
            # use the webbrowser module as second step.
            webbrowser.open_new_tab(url)
    else:
        webbrowser.open_new_tab(url)


# The started program as absolute path; the application may change its working
# directory later
_ARGV0 = str(Path(sys.argv[0]).absolute()) if sys.argv and sys.argv[0] else ""


def restart_app(args: list[str] | None = None) -> NoReturn:
    """Restart the application; never returns.

    Call it at the end, after the GUI main loop has ended and all resources
    are released (e.g. a :class:`wx.SingleInstanceChecker`).

    The exit functions (:mod:`atexit`) run before, so e.g. the options are saved
    before the restarted application reads them. A calling shell waits until
    the restarted application is closed, so its prompt appears afterwards: on
    Linux and macOS the process is replaced (same process id); on Windows the
    restarted application runs as child process, which is waited for (the old
    process stays without windows until then).

    ``args`` is the command line; `None` restarts the current program without
    arguments.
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


def _xdg_config_home() -> Path:
    """Return the XDG dir of the user configuration."""
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")


def _get_xdg_user_dirs() -> dict[str, Path]:
    """Return the XDG user dirs in a dict like ``{"DESKTOP": path, ...}``."""
    home = Path.home()
    dirs = {"DESKTOP": home / "Desktop"}
    try:
        fname = _xdg_config_home() / "user-dirs.dirs"
        with fname.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("XDG_") and "=" in line:
                    key, value = line.split("=", 1)
                    value = value.strip('"').replace("$HOME", str(home))
                    # Path("") would be the working directory
                    if value:
                        dirs[key[4:].replace("_DIR", "")] = Path(value)
    except OSError:
        pass
    return dirs


def user_config_dir(
    appname: str | None = None, brand: str | None = None, move: bool = False
) -> Path:
    """Return the user configuration directory for the app and brand.

    If ``move`` is `True` and both are given, an existing application folder
    outside the brand folder is moved into it.
    """
    if sys.platform.startswith("linux"):
        root = _xdg_config_home()
    elif sys.platform.startswith("darwin"):
        root = Path.home() / "Library" / "Preferences"
    else:
        root = Path(os.getenv("APPDATA") or Path.home())

    path = root
    if brand:
        path /= brand
    if appname:
        path /= appname
        if brand and move:
            without_brand = root / appname
            # A brand folder of the same name can't be moved into itself
            can_move = path.parent != without_brand and not path.exists()
            if can_move and without_brand.exists():
                shutil.move(without_brand, path)
                logger.info(
                    "User-config-dir moved from '%s' to '%s'",
                    without_brand,
                    path,
                )
    return path


def site_config_dir(
    appname: str | None = None, brand: str | None = None
) -> Path:
    """Return the site configuration directory for the app and brand."""
    if sys.platform.startswith("linux"):
        path = Path("/etc/xdg")
    elif sys.platform.startswith("darwin"):
        path = Path("/Library/Preferences")
    else:
        path = Path(os.getenv("PROGRAMDATA") or Path.home() / "ProgramData")

    if brand:
        path /= brand
    if appname:
        path /= appname
    return path


# ============================================================================ #
# Drives and special folders

# Drive kinds
#: Drive of unknown kind.
DRIVE_UNKNOWN = "unknown"
#: Floppy disk drive.
DRIVE_FLOPPY = "floppy"
#: Removable disk, e.g. a USB stick.
DRIVE_REMOVABLE = "removable"
#: Local disk.
DRIVE_FIXED = "fixed"
#: Network drive.
DRIVE_REMOTE = "remote"
#: CD or DVD drive.
DRIVE_CDROM = "cdrom"

# File systems of remote and optical drives (posix)
_REMOTE_FS = ("nfs", "nfs4", "cifs", "smbfs", "smb3", "fuse.sshfs", "afpfs")
_CDROM_FS = ("iso9660", "udf")


def get_drives() -> list[tuple[Path, str]]:
    """Return a list of (path, kind) tuples of the drives.

    Windows: all drives. Posix: the root, home and mount points of removable
    and remote drives. The kind is one of the ``DRIVE_*`` constants.
    """
    if IS_WIN32:
        # Lazy: winnt imports ospath and needs pywin32
        from ablib import winnt  # noqa: PLC0415

        return winnt.get_drives()

    drives = [(Path("/"), DRIVE_FIXED), (Path.home(), DRIVE_FIXED)]
    try:
        with Path("/proc/mounts").open(encoding="utf-8") as fobj:
            mounts = [line.split()[1:3] for line in fobj if line.strip()]
    except OSError:
        mounts = []
        volumes = Path("/Volumes")  # macOS
        if volumes.is_dir():
            for path in sorted(volumes.iterdir()):
                mounts.append([path.as_posix(), ""])

    for mountpoint, fstype in mounts:
        # Blanks and backslashes are octal escapes there, e.g. "\040"
        mountpoint = re.sub(
            r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), mountpoint
        )
        if mountpoint.startswith(
            ("/media/", "/run/media/", "/mnt/", "/Volumes/")
        ):
            if fstype in _REMOTE_FS:
                kind = DRIVE_REMOTE
            elif fstype in _CDROM_FS:
                kind = DRIVE_CDROM
            else:
                kind = DRIVE_REMOVABLE
            drives.append((Path(mountpoint), kind))
        elif fstype in _REMOTE_FS:
            drives.append((Path(mountpoint), DRIVE_REMOTE))
    return drives


def get_volume_name(path: StrPath) -> str:
    """Return the volume name of the drive (Windows) or the base name."""
    if IS_WIN32:
        # Lazy: winnt imports ospath and needs pywin32
        from ablib import winnt  # noqa: PLC0415

        return winnt.get_volume_name(path)
    return Path(path).name or os.sep


def get_special_folders() -> list[tuple[str, Path]]:
    """Return a list of (name, path) tuples of the existing special folders."""
    if IS_WIN32:
        # Lazy: winnt imports ospath and needs pywin32
        from ablib import winnt  # noqa: PLC0415

        return winnt.get_special_folders()

    xdg = _get_xdg_user_dirs()
    candidates = [
        (_("Home"), Path.home()),
        (_("Desktop"), xdg.get("DESKTOP")),
        (_("Documents"), xdg.get("DOCUMENTS")),
        (_("Downloads"), xdg.get("DOWNLOAD")),
        (_("Pictures"), xdg.get("PICTURES")),
        (_("Application data"), _xdg_config_home()),
        # Only listed as folder to show, never written to
        (_("Temporary directory"), Path(os.environ.get("TMPDIR") or "/tmp")),  # noqa: S108
    ]
    return [
        (name, path)
        for name, path in candidates
        if path is not None and path.is_dir()
    ]


# ============================================================================ #
# Size formatting functions

#: Decimal size units (SI) in bytes: B, KB, MB, GB and TB.
SIZE_UNITS = {"B": 1, "KB": 10**3, "MB": 10**6, "GB": 10**9, "TB": 10**12}


def __getfilesize(path_or_int: float | StrPath) -> float:
    """Return the size of the file, or a given size unchanged, in bytes.

    The size of a directory is that of all its files; it is 0 if unreadable.
    """
    if isinstance(path_or_int, (str, os.PathLike)):
        try:
            path = Path(path_or_int)
            if path.is_file():
                return path.stat().st_size
            else:
                return Info(path).size
        except (OSError, ValueError):
            return 0
    else:
        return path_or_int


def _format_size(
    path_or_int: float | StrPath, unit: str, precision: int = 0
) -> str:
    """Return the size as string in a unit of :data:`SIZE_UNITS`.

    A size between 0 and 1 unit shows at least the smallest value of the
    precision.

    :param path_or_int: File, directory or size in bytes.
    :param unit: Unit of the result.
    :param precision: Number of decimal places.
    """
    size = __getfilesize(path_or_int) / SIZE_UNITS[unit]
    if 0 < size < 1:
        size = max(size, 10**-precision)
    return "{:.{}f} {}".format(size, precision, unit)


def b(path_or_int: float | StrPath) -> str:
    """Return the size of a file, or a number of bytes, as string in B."""
    return f"{__getfilesize(path_or_int)} B"


def kb(path_or_int: float | StrPath, precision: int = 0) -> str:
    """Return the size in KB; ``precision`` is the number of decimals."""
    return _format_size(path_or_int, "KB", precision)


def mb(path_or_int: float | StrPath, precision: int = 0) -> str:
    """Return the size in MB; ``precision`` is the number of decimals."""
    return _format_size(path_or_int, "MB", precision)


def gb(path_or_int: float | StrPath, precision: int = 0) -> str:
    """Return the size in GB; ``precision`` is the number of decimals."""
    return _format_size(path_or_int, "GB", precision)


def tb(path_or_int: float | StrPath, precision: int = 0) -> str:
    """Return the size in TB; ``precision`` is the number of decimals."""
    return _format_size(path_or_int, "TB", precision)


def ab(path_or_int: float | StrPath, with_bytes: bool = False) -> str:
    """Return the size as string in the best unit from B to TB.

    ``with_bytes`` also shows the value in bytes.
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


def _escape_brackets(pattern: str) -> str:
    """Escape the brackets of a pattern, so they match literally."""
    return re.sub(r"[][]", lambda m: f"[{m[0]}]", pattern)


def get_optimize_filterstr(filterstr: str) -> str:
    """Return the filter string as pattern for :mod:`fnmatch`.

    A string without wildcards (``*, ?``) is enclosed in ``*``, so that it
    matches as substring. Brackets match literally.
    """
    pattern = _escape_brackets(filterstr)
    if filterstr and not IS_WILDCARD.search(filterstr):
        return f"*{pattern}*"
    return pattern


def get_filter2pattern(pattern: str) -> "Filter":
    """Return the :class:`Filter` of a filter pattern string.

    An empty ``pattern`` matches all. File filter pattern conditions:

    - A filter accepts wildcards (``*, ?``); brackets match literally.
    - A filter is matched against the whole path.
    - A bang (!) before a filter makes it an excluding filter.
    - Multiple filters can be separated with a vertical bar (|).
    - Environment variables are expanded.
    - Excluding filters always operate after including filters.

    Examples: ``*.py|*.txt``, ``*.py|*.txt|!*config*``, ``!*.pyc``.
    """
    pattern = _escape_brackets(_expand_text(pattern))

    # Separate include and exclude path filters
    include, exclude = [], []
    for f in pattern.split("|"):
        if f:
            if f.startswith("!"):
                exclude.append(f[1:])
            else:
                include.append(f)

    return Filter(include or True, exclude)


def get_dirs2pattern(pattern: StrPath, normalize: bool = False) -> list[Path]:
    """Return all directory paths matching a glob-style path pattern.

    ``pattern`` accepts wildcards (``*, ?``); brackets match literally (e.g. a
    directory named ``[old]``). An empty pattern matches nothing. A pattern
    without wildcards also returns an existing file. ``normalize`` normalises
    the pattern.

    Examples: ``c:/mydir/*``, ``c:/*/*/mydir``, ``c:/*/*dir2*/mydir``.
    """
    pattern = os.fspath(pattern)
    if not pattern:
        return []
    if normalize:
        pattern = os.path.normpath(pattern)
    path = expand(pattern)
    if not IS_WILDCARD.search(str(path)):
        return [path] if path.exists() else []

    anchor = Path(path.anchor)
    rest = _escape_brackets(str(path.relative_to(anchor)))
    return [p for p in anchor.glob(rest) if p.is_dir()]


def get_info2pattern(
    pattern: str, normalize: bool = False
) -> tuple["Info", bool]:
    r"""Return a tuple of (:class:`Info`, is_excluded) for a path pattern.

    ``normalize`` normalises the pattern.

    Path pattern conditions:

    - A pattern starting with a bang (!) is excluded.
    - A pattern can be a directory pattern or a full file path.
    - A pattern ending with ``/**`` or ``\**`` also searches the subdirs.
    - A pattern can contain environment variables ($name, ${name} or %name%
      [windows]).
    - A pattern can have wildcards (``*, ?``); brackets match literally.
    - Excluding patterns always operate after including patterns.
    - One or more file filter patterns can follow the path pattern (see
      :func:`get_filter2pattern`).

    Examples::

        c:\mypath
        c:\mypath|*.html
        c:\mypath\*
        c:\mypath\**
        c:\mypath\*|*.py|*.exe
        c:\mypath\**|*.py|*.exe
        !c:\mypath\*|*.py|*.exe
        c:\mypath\*|!*.pyc
        c:\mypath\*|*.py|!*config*|*.txt
        !c:\mypath\*|*.py|!*.pyc|*.txt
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

    tops = get_dirs2pattern(pattern, normalize)

    return Info(*tops, fp=pfilter, dp="*", subdir=subdir), exclude


# ============================================================================ #
# Path filter and info classes


class Filter:
    """Filter for paths by patterns, ignoring case except for regexes."""

    def __init__(
        self, include: FilterPattern, exclude: FilterPattern = None
    ) -> None:
        """Set the patterns.

        :param include: Shell pattern, list of shell patterns, regular
            expression object, or a boolean for all or nothing. An empty value
            matches nothing, or everything if ``exclude`` is given.
        :param exclude: Same as ``include``, but for excluding from the included
            paths.
        :raises ValueError: If a pattern has another type.
        """
        self.include = self.__compile_pattern(include)
        self.exclude = self.__compile_pattern(exclude)

        # IMPORTANT! Switch 'include' to True, if only 'exclude' was set
        if self.exclude and not self.include:
            self.include = True

    def __compile_pattern(
        self, pattern: FilterPattern
    ) -> bool | re.Pattern[str]:
        """Compile a pattern or raise :exc:`ValueError` if its type is wrong."""
        if not pattern:
            return False
        elif isinstance(pattern, (re.Pattern, bool)):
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

    def match(self, name: StrPath) -> bool:
        """Return `True` if the path is included and not excluded."""
        name = os.fspath(name)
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
    """Path entry, similar to :class:`os.DirEntry`."""

    def __init__(
        self,
        path: StrPath,
        typ: int = 0,
        st: os.stat_result | None = None,
        name: str | None = None,
    ) -> None:
        """Set the path and its known properties.

        :param path: Path.
        :param typ: Path type: 0 file, 1 dir, 2 empty dir.
        :param st: Stat result of the path; `None` reads it.
        :param name: Base name; `None` takes the path's name.
        """
        self.path = Path(path)
        self.typ = typ
        self.st = st or self.path.lstat()
        self.name = name or self.path.name

    def is_dir(self) -> bool:
        """Return `True` for a directory."""
        return self.typ > 0

    def is_empty_dir(self) -> bool:
        """Return `True` for a directory without any entry."""
        return self.typ == 2

    def is_file(self) -> bool:
        """Return `True` for a file."""
        return not self.typ

    def stat(self) -> os.stat_result:
        """Return the stat result of the path."""
        return self.st


class Info:
    """Files and directories below a set of roots."""

    def __init__(
        self,
        *roots: StrPath,
        fp: FilterPattern | Filter = "*",
        dp: FilterPattern | Filter = "*",
        subdir: bool = True,
        match_whole_path: bool = True,
        follow_links: bool = False,
    ) -> None:
        """Set the roots and what to collect.

        :param roots: Top roots; environment variables are expanded, empty roots
            are skipped.
        :param fp: File filter: a :class:`Filter` or a pattern for its
            :code:`include`. An empty value matches nothing.
        :param dp: Same as ``fp``, but for directories.
        :param subdir: Search all subdirectories, too.
        :param match_whole_path: Match the whole paths against the filters, so
            a pattern for names needs a leading asterisk, like ``*btn*.png``;
            otherwise match only the base names.
        :param follow_links: Treat symbolic links like their targets, but skip
            those leading back to a directory being searched; otherwise links
            are skipped, except a root that links to a file.
        """
        # Path("") would be the working directory
        self.roots = [expand(r) for r in roots if os.fspath(r)]
        self.file_filter = fp if isinstance(fp, Filter) else Filter(fp)
        self.dir_filter = dp if isinstance(dp, Filter) else Filter(dp)
        self.subdir = subdir
        self.match_whole_path = match_whole_path
        self.follow_links = follow_links

        # It is always False at class initializing and always True after
        # calling self.update(). If one of the class property attribute
        # is calling, the buffers will be loaded first if it wasn't done before.
        self.buffers_loaded = False

    # ========== #

    def __iter__(self) -> Iterator[Entry]:
        """Iterate over all roots, see :meth:`walk`."""
        return iter(self.walk())

    def __is_match(self, entry: Entry) -> bool:
        """Return `True` if the entry matches the filter of its type."""
        name = entry.path if self.match_whole_path else entry.name
        if entry.is_dir():
            return self.dir_filter.match(name)
        else:
            return self.file_filter.match(name)

    # ========== #

    def walk(
        self, onerror: Callable[[OSError], object] | None = None
    ) -> Iterator[Entry]:
        """Walk through all roots and yield an :class:`Entry` per match.

        ``onerror`` is called with each :exc:`OSError`, as in :func:`os.walk`.
        """
        follow = self.follow_links
        active: list[os.stat_result] = []  # dirs being searched, for loops

        def scantree(parent: Entry, level: int = 0) -> Iterator[Entry]:
            if not follow:
                yield from scandir(parent, level)
                return
            try:
                # The stat of a scandir entry has no inode on Windows
                st = parent.path.stat()
            except OSError as err:
                if onerror:
                    onerror(err)
                return
            if any(os.path.samestat(st, other) for other in active):
                return
            active.append(st)
            try:
                yield from scandir(parent, level)
            finally:
                active.pop()

        # os.scandir, unlike Path.walk, gives each entry's stat without an
        # extra call on Windows, which is much faster on network drives
        def scandir(parent: Entry, level: int) -> Iterator[Entry]:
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
                        isfile = os_dir_entry.is_file(follow_symlinks=follow)
                        st = os_dir_entry.stat(follow_symlinks=follow)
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
                isfile = root.is_file()
                st = root.stat(follow_symlinks=follow)
            except OSError as err:
                if onerror is not None:
                    onerror(err)
                continue

            if isfile:
                entry = Entry(root, typ=0, st=st)
                if self.__is_match(entry):
                    yield entry  # file
            elif not stat.S_ISLNK(st.st_mode):
                yield from scantree(Entry(root, typ=1, st=st))

    def update(self) -> Self:
        """Read the paths again; return the instance itself."""
        self._emptydirs: dict[Path, Entry] = {}
        self._dirs: dict[Path, Entry] = {}
        self._files: dict[Path, Entry] = {}
        self._errors: dict[Path, OSError] = {}
        self._size = 0

        def onerror(err: OSError) -> None:
            if err.filename is not None:
                self._errors[Path(err.filename)] = err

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
    def emptydirs(self) -> dict[Path, Entry]:
        """The entries of the empty directories by path."""
        if not self.buffers_loaded:
            self.update()
        return self._emptydirs

    @property
    def dirs(self) -> dict[Path, Entry]:
        """The entries of all directories by path, including the empty ones."""
        if not self.buffers_loaded:
            self.update()
        return self._dirs

    @property
    def files(self) -> dict[Path, Entry]:
        """The entries of the files by path."""
        if not self.buffers_loaded:
            self.update()
        return self._files

    @property
    def errors(self) -> dict[Path, OSError]:
        """The errors by path."""
        if not self.buffers_loaded:
            self.update()
        return self._errors

    @property
    def size(self) -> int:
        """The total size of the files in bytes."""
        if not self.buffers_loaded:
            self.update()
        return self._size


# ============================================================================ #


class FileCache:
    """Local cache of files that detects modified ones.

    It helps to open network files faster and tells if a file has to be
    reloaded.
    """

    def __init__(
        self, cachedir: StrPath | None, auto_create: bool = True
    ) -> None:
        """Set the cache directory.

        :param cachedir: Local cache directory; with `None` or an empty path
            only the file states are kept.
        :param auto_create: Create the cache directory if it doesn't exist.
        """
        # Path("") would be the working directory
        self.cachedir = Path(cachedir) if cachedir else None
        self.auto_create = auto_create

        self.file_stats: dict[Path, tuple[float, int]] = {}

    def __file_stat(self, path: StrPath | None) -> tuple[float, int] | None:
        """Return a tuple of mtime and size of a path, or `None` if invalid."""
        if not path:
            return None
        try:
            st = Path(path).stat()
            return (st.st_mtime, st.st_size)
        except OSError:
            return None

    @staticmethod
    def __build_cached_path(cachedir: Path, path: Path) -> Path:
        """Return the path of the cached copy of ``path``."""
        name = ablib.etc.insert_hash(path.name, index=".", inp=str(path))
        return cachedir / name

    # ========== #

    def modified(self, *paths: StrPath) -> bool:
        """Return `True` if one of the files is new or changed.

        That means since the last :meth:`add`. Missing files are ignored.
        """
        for path in paths:
            curstat = self.__file_stat(path)
            if not curstat:
                continue
            if curstat != self.file_stats.get(Path(path)):
                logger.debug("Modified file cache: %s", path)
                return True
        return False

    def add(self, path: StrPath) -> None:
        """Add ``path`` to the cache directory and update the file states.

        Without a cache directory only the file states are updated. Any
        :exc:`OSError` is ignored.
        """
        try:
            src_stat = self.__file_stat(path)
            if not src_stat:
                return

            src = Path(path)
            self.file_stats[src] = src_stat
            if self.cachedir is None:
                return

            if self.auto_create and not self.cachedir.exists():
                self.cachedir.mkdir(parents=True)

            dst = self.__build_cached_path(self.cachedir, src)
            dst_stat = self.__file_stat(dst)
            if dst_stat and src_stat == dst_stat:
                return

            shutil.copy2(src, dst)
            logger.debug("Add to file cache: %s", src)
        except OSError:
            pass

    def get(self, path: StrPath) -> Path:
        """Return ``path`` from the cache if possible, else ``path`` itself."""
        path = Path(path)
        if self.cachedir is None:
            return path
        cachepath = self.__build_cached_path(self.cachedir, path)
        if cachepath.exists():
            return cachepath
        return path

    def reset_file_stat(self, path: StrPath) -> None:
        """Forget the file state, so :meth:`modified` returns `True`."""
        self.file_stats.pop(Path(path), None)
