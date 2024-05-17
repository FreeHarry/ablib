# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains some windows nt specific classes and functions.
"""

import os
import struct

import pythoncom
import win32api
import win32clipboard
import win32com.client
import win32process

try:
    import wx
except ImportError:
    wx = None
from win32com.shell import shell, shellcon

from ablib import ospath

# Define the drop effect format for setting/getting clipboard drop effects
DROPEFFECT_FORMAT = win32clipboard.RegisterClipboardFormat(
    shellcon.CFSTR_PREFERREDDROPEFFECT
)

# ============================================================================ #
# Misc windows nt specific functions


def make_drive_logical(path, surrogate=None):
    sharepoint, tail = os.path.splitdrive(path)
    if len(sharepoint) == 2 and sharepoint.endswith(":"):
        return path
    drives = win32api.GetLogicalDriveStrings().split("\0")[:-1]
    for drive in drives:
        try:
            if os.path.samefile(drive, sharepoint):
                return os.path.join(drive, tail)
        except OSError:
            pass
    return surrogate


# ============================================================================ #
# Some useful windows nt clipboard and shell methods


def __open_clibbrd(flush=False):
    """
    Open the clipboard. If it works, return True else False.
    flush = if True, empties the clipboard after open it
    """
    for i in range(10):  # trys it 10 times to open if it failed!
        try:
            win32clipboard.OpenClipboard()
            if flush:
                win32clipboard.EmptyClipboard()
            return True
        except Exception:
            print("Fail to open clipboard!")
            pass
    return False


def get_paths_from_clipbrd():
    """Get a list of pathnames from clipboard"""
    if __open_clibbrd():
        try:
            if win32clipboard.IsClipboardFormatAvailable(
                win32clipboard.CF_HDROP
            ):
                data = win32clipboard.GetClipboardData(win32clipboard.CF_HDROP)
                return list(data)
        finally:
            win32clipboard.CloseClipboard()
    return []


def set_paths_to_clipbrd(paths, flush=True):
    """
    Set the given list of pathnames to clipboard.
    flush = if True, empties the clipboard before setting the paths
    """
    path_str = "\0".join(paths) + "\0\0"
    path_bytes = path_str.encode("utf_16_le")
    fmt = "lllll{}s".format(len(path_bytes))

    df = struct.pack(fmt, 20, 0, 0, 0, 1, path_bytes)
    if __open_clibbrd(flush=flush):
        try:
            win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, df)
        finally:
            win32clipboard.CloseClipboard()


def get_dropeffect_from_clipbrd():
    """
    Get the current drag effect. Only successful on win32 platform!
    Return values are (None=not found; 1|5=copy; 2=move)
    """
    dropeffect = None
    if __open_clibbrd():
        try:
            if win32clipboard.IsClipboardFormatAvailable(DROPEFFECT_FORMAT):
                data = win32clipboard.GetClipboardData(DROPEFFECT_FORMAT)
                dropeffect = struct.unpack("i", data)[0]
        finally:
            win32clipboard.CloseClipboard()
    return dropeffect


def set_dropeffect_to_clipbrd(move=False, flush=False):
    """
    Set the current drag effect. Only successful on win32 platform!
    move = if True, set 'move' effect otherwise 'copy' effect
    flush = if True, empties the clipboard before setting the dropeffect
    """
    dropeffect = move and shellcon.DROPEFFECT_MOVE or shellcon.DROPEFFECT_COPY
    if __open_clibbrd(flush=flush):
        try:
            flag = struct.pack("i", dropeffect)[:3]
            win32clipboard.SetClipboardData(DROPEFFECT_FORMAT, flag)
        finally:
            win32clipboard.CloseClipboard()


def del2recycler(*paths, **kwargs):
    """
    Delete files/dirs to recycler with the win32 recycle method.
    paths = pathnames as arguments
    allowundo = allow undo; the pahts are deleting to the win32 recycler
    silent = delete without user query
    window = the current window or None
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
        try:
            win = kwargs.get("window") or wx.GetApp().GetTopWindow()
        except AttributeError:
            win = None

    # Delete paths over windows delete dialog
    SHFILEOPSTRUCT = (
        win and win.GetHandle() or None,
        shellcon.FO_DELETE,
        "\0".join(paths),  # a null-separated path string
        None,
        flag,
        None,
        None,
    )
    return shell.SHFileOperation(SHFILEOPSTRUCT)


def insert2dir(*paths, **kwargs):
    """
    Insert files/dirs to directory with the win32 copy method.
    paths = pathnames as arguments
    dir = the destination directory
    do_move = if True move the paths, else copy it
    window = the current window
    """
    if not paths:
        return

    dname = kwargs.get("dir")
    do_move = kwargs.get("do_move")
    try:
        win = kwargs.get("window") or wx.GetApp().GetTopWindow()
    except AttributeError:
        win = None

    # Test, whether srcdir is dstdir
    flag = 0
    if ospath.samepath(dname, os.path.dirname(paths[0])):
        flag = shellcon.FOF_RENAMEONCOLLISION

    # Copy or move paths over windows copy dialog
    SHFILEOPSTRUCT = (
        win and win.GetHandle() or None,
        (do_move and shellcon.FO_MOVE or shellcon.FO_COPY),
        "\0".join(paths),  # a null-separated path string
        dname,
        flag,
        None,
        None,
    )
    return shell.SHFileOperation(SHFILEOPSTRUCT)


# ============================================================================ #


class Process:
    def __init__(self):
        """Create and initialize wmi for accessing processes"""
        self.wmi = win32com.client.GetObject("winmgmts:")
        win32com.client.Dispatch(self.wmi._oleobj_)
        self.update()  # initialize buffers!

    # ========== #

    def update(self):
        """Do updating the internal process buffers"""
        plist = list(self.wmi.ExecQuery("SELECT * FROM Win32_Process"))
        self.proc2pid = dict((p.ProcessId, p) for p in plist)
        self.proc2name = {}
        for p in plist:
            self.proc2name.setdefault(p.Name, []).append(p)

    def get_current_pid(self):
        """Return the current process id"""
        return win32process.GetCurrentProcessId()

    def get_property_value(self, pid, property_name):
        """
        Return the value to the given process id and property name.
        See https://msdn.microsoft.com/en-us/library/aa394372(v=vs.85).aspx
        """
        process = self.proc2pid.get(pid)
        if process:
            return getattr(process, property_name, None)

    def get_names(self):
        """Return all process names"""
        return list(self.proc2name.keys())

    def get_pids(self):
        """Return all process ids"""
        return list(self.proc2pid.keys())

    def get_name2pid(self, pid):
        """Return the process name to the given process id"""
        process = self.proc2pid.get(pid)
        if process:
            return process.Name

    def get_pids2name(self, name):
        """Return a list of process ids to the given process name"""
        processes = self.proc2name.get(name)
        if processes:
            return sorted(p.ProcessId for p in processes)
        return []

    def get_child_pids(self, pid):
        """Return all child process ids to the given process id"""
        total = [
            (p, self.get_property_value(p, "ParentProcessId"))
            for p in self.get_pids()
        ]

        def _collect(parent):
            children = []
            for p, pp in total:
                if p != pp == parent:
                    children.append(p)
                    children.extend(_collect(p))
            return children

        return _collect(pid)

    def terminate(self, pid_or_name, exitcode=0):
        """
        Terminate the given process with the given exitcode.
        If something works wrong the error is returned.
        """
        try:
            if isinstance(pid_or_name, int):
                pids = [pid_or_name]
            else:
                pids = self.get_pids2name(pid_or_name)

            for pid in pids:
                handle = win32api.OpenProcess(1, False, pid)
                win32api.TerminateProcess(handle, exitcode)
                win32api.CloseHandle(handle)
        except Exception as err:
            return err


class Link:
    def __init__(self, filename=None):
        """Create a link-object"""
        self.link = pythoncom.CoCreateInstance(
            shell.CLSID_ShellLink,
            None,
            pythoncom.CLSCTX_INPROC_SERVER,
            shell.IID_IShellLink,
        )

        self.filename = None
        if filename:
            self.load(filename)

    # ========== #

    def load(self, filename):
        """Load the link from the given path"""
        self.link.QueryInterface(pythoncom.IID_IPersistFile).Load(filename)
        self.filename = filename  # store for later

    def save(self, filename=None):
        """Save the link"""
        self.link.QueryInterface(pythoncom.IID_IPersistFile).Save(
            filename or self.filename, 0
        )

    def get_arguments(self):
        """Retrieves the cmd-line args associated with a link"""
        return self.link.GetArguments()

    def set_arguments(self, argstring):
        """Sets the cmd-line args associated with a link"""
        return self.link.SetArguments(argstring)

    def get_description(self):
        """Retrieves the description string for a link"""
        return self.link.GetDescription()

    def set_description(self, desc):
        """Sets the description string for a link"""
        return self.link.SetDescription(desc)

    def get_icon_location(self):
        """Retrieves the location (path and index) of the icon for a link"""
        return self.link.GetIconLocation()

    def set_icon_location(self, path, index):
        """Sets the location (path and index) of the icon for a link"""
        return self.link.SetIconLocation(path, index)

    def get_path(self, flags=shell.SLGP_UNCPRIORITY):
        """Retrieves the location (path and win32_find_data) for a link"""
        return self.link.GetPath(flags)

    def set_path(self, path):
        """Sets the path of a link."""
        return self.link.SetPath(path)

    def set_relative_path(self, path):
        """Sets the relative path for a link"""
        return self.link.SetRelativePath(path)

    def get_working_dir(self):
        """Retrieves the working directory for a link"""
        return self.link.GetWorkingDirectory()

    def set_working_dir(self, path):
        """Sets the working directory for a link"""
        return self.link.SetWorkingDirectory(path)

    def get_show_command(self):
        """Retrieves the show (SW_) command for a link"""
        return self.link.GetShowCmd()

    def set_show_command(self, constant):
        """Sets the show (SW_) command for a link"""
        return self.link.SetShowCmd(constant)
