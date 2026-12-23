"""Windows-specific classes and functions."""

import logging
import os
import struct
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Protocol, Required, TypedDict, Unpack

# pywin32 ships no stubs; it's only installed on Windows
import pythoncom  # ty: ignore[import-not-found]
import pywintypes  # ty: ignore[import-not-found]
import win32api  # ty: ignore[import-not-found]
import win32clipboard  # ty: ignore[import-not-found]
import win32com.client  # ty: ignore[import-not-found]
import win32file  # ty: ignore[import-not-found]
import win32wnet  # ty: ignore[import-not-found]

try:
    import wx
except ImportError:
    wx = None
from win32com.shell import shell, shellcon  # ty: ignore[import-not-found]

from ablib import ospath
from ablib.etc import _  # init gettext translation
from ablib.ospath import StrPath

# Define the drop effect format for setting/getting clipboard drop effects
DROPEFFECT_FORMAT = win32clipboard.RegisterClipboardFormat(
    shellcon.CFSTR_PREFERREDDROPEFFECT
)

logger = logging.getLogger(__name__)

# Exceptions of pywin32; both inherit directly from Exception
WIN32_ERRORS = (pywintypes.error, pywintypes.com_error)

# ============================================================================ #
# Types


class Window(Protocol):
    """A parent window, e.g. a :class:`wx.Window`."""

    def GetHandle(self) -> int: ...  # noqa: N802 - mirrors wx.Window


class RecycleOptions(TypedDict, total=False):
    """Options of :func:`del2recycler`."""

    allowundo: bool
    silent: bool
    window: Window | None


class InsertOptions(TypedDict, total=False):
    """Options of :func:`insert2dir`."""

    dir: Required[StrPath]
    do_move: bool
    window: Window | None


# ============================================================================ #
# Misc windows nt specific functions


def get_drive_unc_map(swap: bool = False) -> dict[str, str]:
    """Return a dict mapping the drive letters to their UNC share points.

    ``swap`` maps vice versa, with the share points in lowercase; the first
    drive of a share point is used.
    """
    mapping = {}
    for drive in os.listdrives():
        drive_letter = drive[:2]  # e.g. 'Z:'
        try:
            unc_share = win32wnet.WNetGetConnection(drive_letter)
        except WIN32_ERRORS:  # local drive or no UNC mapping
            continue
        if swap:
            mapping.setdefault(unc_share.lower(), drive_letter)
        else:
            mapping[drive_letter] = unc_share
    return mapping


def unc_to_drive(path: StrPath, surrogate: StrPath | None = None) -> Path:
    """Return the path with its UNC share point replaced by a drive letter.

    ``surrogate`` is returned if no drive matches; with `None`, the path is
    returned unchanged.
    """
    path = Path(path)
    # Return it unchanged if path starts with a drive letter or is relative.
    if not path.drive.startswith("\\\\"):
        return path

    # Find matching UNC prefix
    drive = get_drive_unc_map(swap=True).get(path.drive.lower())
    if drive:
        return Path(drive + "\\", path.relative_to(path.anchor))
    elif surrogate is not None:
        return Path(surrogate)
    logger.debug("Error while resolving UNC path: %s", path.drive)
    return path


def get_drives() -> list[tuple[Path, str]]:
    r"""Return a list of (path, kind) tuples of all drives.

    The paths are the drive roots, e.g. ``C:\``. For the kinds see
    :func:`ablib.ospath.get_drives`.
    """
    drives = []
    for drive in os.listdrives():
        typ = win32file.GetDriveType(drive)
        letter = drive.rstrip("\\")
        if letter in ("A:", "B:") and typ == win32file.DRIVE_REMOVABLE:
            kind = ospath.DRIVE_FLOPPY
        elif typ in (win32file.DRIVE_REMOVABLE, win32file.DRIVE_RAMDISK):
            kind = ospath.DRIVE_REMOVABLE
        elif typ == win32file.DRIVE_FIXED:
            kind = ospath.DRIVE_FIXED
        elif typ == win32file.DRIVE_REMOTE:
            kind = ospath.DRIVE_REMOTE
        elif typ == win32file.DRIVE_CDROM:
            kind = ospath.DRIVE_CDROM
        else:
            kind = ospath.DRIVE_UNKNOWN
        drives.append((Path(drive), kind))
    return drives


def get_volume_name(path: StrPath) -> str:
    """Return the volume name of the path's drive or an empty string."""
    try:
        return win32api.GetVolumeInformation(Path(path).drive + "\\")[0]
    except WIN32_ERRORS:
        return ""


def get_special_folders() -> list[tuple[str, Path]]:
    """Return a list of (name, path) tuples of the existing special folders."""
    csidl_or_env = [
        ("USERPROFILE", _("User profile")),
        ("ALLUSERSPROFILE", _("All users profile")),
        (shellcon.CSIDL_DESKTOP, _("Desktop")),
        (shellcon.CSIDL_COMMON_DESKTOPDIRECTORY, _("All users desktop")),
        (shellcon.CSIDL_PERSONAL, _("Documents")),
        ("APPDATA", _("Application data")),
        ("HOMEDRIVE", _("Home drive")),
        (shellcon.CSIDL_FAVORITES, _("Favorites")),
        (shellcon.CSIDL_NETHOOD, _("Network")),
        (shellcon.CSIDL_STARTMENU, _("Start menu")),
        (shellcon.CSIDL_RECENT, _("Recent")),
        (shellcon.CSIDL_HISTORY, _("History")),
        (shellcon.CSIDL_STARTUP, _("Autostart")),
        (shellcon.CSIDL_SYSTEM, _("System directory")),
        ("TEMP", _("Temporary directory")),
        ("PROGRAMFILES", _("Programs")),
    ]
    folders = []
    for key, name in csidl_or_env:
        try:
            if isinstance(key, int):
                path = shell.SHGetSpecialFolderPath(-1, key, 0)
            else:
                path = os.environ[key]
        except (*WIN32_ERRORS, KeyError):  # not available on this system
            continue
        if key == "HOMEDRIVE":
            path += "\\"  # "C:" alone would be the working directory there
        folder = Path(path)
        if folder.is_dir():
            folders.append((name, folder))
    return folders


def get_link_target(path: StrPath) -> Path | None:
    """Return the target of a Windows link (``*.lnk``) or the path itself.

    It is `None` if the link can't be read or has no file system target.
    """
    if ospath.is_link(path):
        try:
            target = Link(path).get_path()[0]
        except WIN32_ERRORS:
            return None
        # Path("") would be the working directory
        return Path(target) if target else None
    return Path(path)


# ============================================================================ #
# Some useful windows nt clipboard and shell methods


def __open_clibbrd(flush: bool = False) -> bool:
    """Open the clipboard; return `True` on success.

    ``flush`` also empties it.
    """
    for _i in range(10):  # tries it 10 times to open if it failed!
        try:
            win32clipboard.OpenClipboard()
            if flush:
                win32clipboard.EmptyClipboard()
            return True
        except WIN32_ERRORS:
            print("Fail to open clipboard!")
            pass
    return False


def get_paths_from_clipbrd() -> list[Path]:
    """Return the paths in the clipboard."""
    if __open_clibbrd():
        try:
            if win32clipboard.IsClipboardFormatAvailable(
                win32clipboard.CF_HDROP
            ):
                data = win32clipboard.GetClipboardData(win32clipboard.CF_HDROP)
                return [Path(p) for p in data]
        finally:
            win32clipboard.CloseClipboard()
    return []


def set_paths_to_clipbrd(paths: Iterable[StrPath], flush: bool = True) -> None:
    """Set the paths to the clipboard; ``flush`` empties it before."""
    path_str = "\0".join(os.fspath(p) for p in paths) + "\0\0"
    path_bytes = path_str.encode("utf_16_le")
    fmt = f"lllll{len(path_bytes)}s"

    df = struct.pack(fmt, 20, 0, 0, 0, 1, path_bytes)
    if __open_clibbrd(flush=flush):
        try:
            win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, df)
        finally:
            win32clipboard.CloseClipboard()


def get_dropeffect_from_clipbrd() -> int | None:
    """Return the drop effect of the clipboard.

    It is `None` if not found, 1 or 5 for copy, 2 for move.
    """
    dropeffect = None
    if __open_clibbrd():
        try:
            if win32clipboard.IsClipboardFormatAvailable(DROPEFFECT_FORMAT):
                data = win32clipboard.GetClipboardData(DROPEFFECT_FORMAT)
                dropeffect = struct.unpack("i", data[:4].ljust(4, b"\0"))[0]
        finally:
            win32clipboard.CloseClipboard()
    return dropeffect


def set_dropeffect_to_clipbrd(move: bool = False, flush: bool = False) -> None:
    """Set the drop effect of the clipboard to copy, or to move.

    ``flush`` empties the clipboard before.
    """
    dropeffect = (move and shellcon.DROPEFFECT_MOVE) or shellcon.DROPEFFECT_COPY
    if __open_clibbrd(flush=flush):
        try:
            flag = struct.pack("i", dropeffect)
            win32clipboard.SetClipboardData(DROPEFFECT_FORMAT, flag)
        finally:
            win32clipboard.CloseClipboard()


def del2recycler(
    *paths: StrPath, **kwargs: Unpack[RecycleOptions]
) -> tuple[int, bool] | None:
    """Delete files or dirs with the Windows shell.

    The option :code:`allowundo` moves the paths to the recycle bin,
    :code:`silent` deletes without asking, and :code:`window` is the parent
    window (by default the top window of the wx app, if any).

    Return a tuple of (error code, aborted), or `None` without paths.
    """
    if not paths:
        return
    win, flag = None, 0
    if kwargs.get("allowundo"):
        flag = flag | shellcon.FOF_ALLOWUNDO
    if kwargs.get("silent"):
        flag = (
            flag
            | shellcon.FOF_SILENT
            | shellcon.FOF_NOCONFIRMATION
            | shellcon.FOF_NOERRORUI
        )
    else:
        # Without wx or app, the AttributeError gives no parent window
        try:
            win = kwargs.get("window") or wx.GetApp().GetTopWindow()  # ty: ignore[missing-union-attribute, missing-attribute]
        except AttributeError:
            win = None

    # Delete paths over windows delete dialog
    file_op = (
        (win and win.GetHandle()) or None,
        shellcon.FO_DELETE,
        "\0".join(os.fspath(p) for p in paths),  # a null-separated path string
        None,
        flag,
        None,
        None,
    )
    return shell.SHFileOperation(file_op)


def insert2dir(
    *paths: StrPath, **kwargs: Unpack[InsertOptions]
) -> tuple[int, bool] | None:
    """Copy or move files or dirs into a directory with the Windows shell.

    The option :code:`dir` is the destination directory, :code:`do_move` moves
    the paths instead of copying them, and :code:`window` is the parent window
    (by default the top window of the wx app, if any).

    Return a tuple of (error code, aborted), or `None` without paths.
    """
    if not paths:
        return

    dname = os.fspath(kwargs["dir"])
    do_move = kwargs.get("do_move")
    # Without wx or app, the AttributeError gives no parent window
    try:
        win = kwargs.get("window") or wx.GetApp().GetTopWindow()  # ty: ignore[missing-union-attribute, missing-attribute]
    except AttributeError:
        win = None

    # Test, whether srcdir is dstdir; Path compares ignoring case
    flag = 0
    if Path(dname) == Path(paths[0]).parent:
        flag = shellcon.FOF_RENAMEONCOLLISION

    # Copy or move paths over windows copy dialog
    file_op = (
        (win and win.GetHandle()) or None,
        ((do_move and shellcon.FO_MOVE) or shellcon.FO_COPY),
        "\0".join(os.fspath(p) for p in paths),  # a null-separated path string
        dname,
        flag,
        None,
        None,
    )
    return shell.SHFileOperation(file_op)


# ============================================================================ #


class Process:
    def __init__(self) -> None:
        """Access the processes as of the last :meth:`update`."""
        self.wmi = win32com.client.GetObject("winmgmts:")
        win32com.client.Dispatch(self.wmi._oleobj_)
        self.update()  # initialize buffers!

    # ========== #

    def update(self) -> None:
        """Read the running processes again."""
        plist = list(self.wmi.ExecQuery("SELECT * FROM Win32_Process"))
        # Processes are dynamic COM objects
        self.proc2pid: dict[int, Any] = {p.ProcessId: p for p in plist}
        self.proc2name: dict[str, list[Any]] = {}
        for p in plist:
            self.proc2name.setdefault(p.Name, []).append(p)

    def get_current_pid(self) -> int:
        """Return the current process id."""
        return os.getpid()

    def get_property_value(self, pid: int, property_name: str) -> object:
        """Return the property of the process, or `None` if not found.

        For the names see
        https://msdn.microsoft.com/en-us/library/aa394372(v=vs.85).aspx.
        """
        process = self.proc2pid.get(pid)
        if process:
            return getattr(process, property_name, None)

    def get_names(self) -> list[str]:
        """Return all process names."""
        return list(self.proc2name.keys())

    def get_pids(self) -> list[int]:
        """Return all process ids."""
        return list(self.proc2pid.keys())

    def get_name2pid(self, pid: int) -> str | None:
        """Return the name of the process, or `None` if not found."""
        process = self.proc2pid.get(pid)
        if process:
            return process.Name

    def get_pids2name(self, name: str) -> list[int]:
        """Return the sorted ids of the processes with this name."""
        processes = self.proc2name.get(name)
        if processes:
            return sorted(p.ProcessId for p in processes)
        return []

    def get_child_pids(self, pid: int) -> list[int]:
        """Return the ids of all descendants of the process."""
        total = [
            (p, self.get_property_value(p, "ParentProcessId"))
            for p in self.get_pids()
        ]

        # Windows reuses pids, so the parents can form a cycle
        seen = {pid}

        def _collect(parent: object) -> list[int]:
            children = []
            for p, pp in total:
                if pp == parent and p not in seen:
                    seen.add(p)
                    children.append(p)
                    children.extend(_collect(p))
            return children

        return _collect(pid)

    def terminate(
        self, pid_or_name: int | str, exitcode: int = 0
    ) -> Exception | None:
        """Terminate the process, or all with the name; return any error."""
        try:
            if isinstance(pid_or_name, int):
                pids = [pid_or_name]
            else:
                pids = self.get_pids2name(pid_or_name)

            for pid in pids:
                handle = win32api.OpenProcess(1, False, pid)
                win32api.TerminateProcess(handle, exitcode)
                win32api.CloseHandle(handle)
        except WIN32_ERRORS as err:
            return err


class Link:
    def __init__(self, filename: StrPath | None = None) -> None:
        """Create a Windows link, or load an existing one."""
        self.link = pythoncom.CoCreateInstance(
            shell.CLSID_ShellLink,
            None,
            pythoncom.CLSCTX_INPROC_SERVER,
            shell.IID_IShellLink,
        )

        self.filename: Path | None = None
        if filename:
            self.load(filename)

    # ========== #

    def load(self, filename: StrPath) -> None:
        """Load the link from the file."""
        self.filename = Path(filename)  # store for later
        persist = self.link.QueryInterface(pythoncom.IID_IPersistFile)
        persist.Load(str(self.filename))

    def save(self, filename: StrPath | None = None) -> None:
        """Save the link to the file, or to the loaded one.

        Raise :exc:`ValueError` if there is neither.
        """
        filename = filename or self.filename
        if filename is None:
            raise ValueError("no filename to save the link to")
        self.link.QueryInterface(pythoncom.IID_IPersistFile).Save(
            os.fspath(filename), 0
        )

    def get_arguments(self) -> str:
        """Return the command line arguments of the link."""
        return self.link.GetArguments()

    def set_arguments(self, argstring: str) -> None:
        """Set the command line arguments of the link."""
        return self.link.SetArguments(argstring)

    def get_description(self) -> str:
        """Return the description of the link."""
        return self.link.GetDescription()

    def set_description(self, desc: str) -> None:
        """Set the description of the link."""
        return self.link.SetDescription(desc)

    def get_icon_location(self) -> tuple[str, int]:
        """Return the path and the index of the icon."""
        return self.link.GetIconLocation()

    def set_icon_location(self, path: StrPath, index: int) -> None:
        """Set the path and the index of the icon."""
        return self.link.SetIconLocation(os.fspath(path), index)

    def get_path(self, flags: int = shell.SLGP_UNCPRIORITY) -> tuple[str, Any]:
        """Return the target path and its :code:`WIN32_FIND_DATA`."""
        return self.link.GetPath(flags)

    def set_path(self, path: StrPath) -> None:
        """Set the target path."""
        return self.link.SetPath(os.fspath(path))

    def set_relative_path(self, path: StrPath) -> None:
        """Set the relative path of the target."""
        return self.link.SetRelativePath(os.fspath(path))

    def get_working_dir(self) -> str:
        """Return the working directory of the link."""
        return self.link.GetWorkingDirectory()

    def set_working_dir(self, path: StrPath) -> None:
        """Set the working directory of the link."""
        return self.link.SetWorkingDirectory(os.fspath(path))

    def get_show_command(self) -> int:
        """Return the show command (``SW_*``) of the link."""
        return self.link.GetShowCmd()

    def set_show_command(self, constant: int) -> None:
        """Set the show command (``SW_*``) of the link."""
        return self.link.SetShowCmd(constant)
