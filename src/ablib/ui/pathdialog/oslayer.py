# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Operating system specific functions of the path dialog: drives, special
folders, deleting, copying, the file clipboard, windows links and icons.
On windows the windows shell is used, on other platforms freedesktop/posix
tools and wx standard functions.

Integrated from the predecessor library hhlib (package hhPathDialog).
"""

import os
import shutil
import subprocess
import sys

import wx

from ablib import ospath
from ablib.etc import _  # init gettext translation
from ablib.ui import clipboard

IS_WIN32 = sys.platform == "win32"

if IS_WIN32:
    import win32api
    import win32file
    from win32com.shell import shell

    from ablib import winnt
    from ablib.ui import filetype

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

# Extension of the windows links
LINK_EXT = ".lnk"

# Cut paths of the file clipboard (posix only)
_cut_paths = []

# ============================================================================ #
# Drives and special folders


def get_drives():
    """Return a list of (path, kind) tuples of all drives or mount points"""
    if IS_WIN32:
        drives = []
        for drive in os.listdrives():
            path = drive.rstrip("\\")
            typ = win32file.GetDriveType(drive)
            if path in ("A:", "B:") and typ == win32file.DRIVE_REMOVABLE:
                kind = DRIVE_FLOPPY
            elif typ in (win32file.DRIVE_REMOVABLE, win32file.DRIVE_RAMDISK):
                kind = DRIVE_REMOVABLE
            elif typ == win32file.DRIVE_FIXED:
                kind = DRIVE_FIXED
            elif typ == win32file.DRIVE_REMOTE:
                kind = DRIVE_REMOTE
            elif typ == win32file.DRIVE_CDROM:
                kind = DRIVE_CDROM
            else:
                kind = DRIVE_UNKNOWN
            drives.append((path, kind))
        return drives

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
    """Return the volume name of the drive or an empty string"""
    if IS_WIN32:
        try:
            return win32api.GetVolumeInformation(path + "\\")[0]
        except Exception:
            return ""
    return os.path.basename(path.rstrip(os.sep)) or os.sep


def get_disk_usage(path):
    """Return (total, free) bytes of the drive or None if not available"""
    try:
        usage = shutil.disk_usage(path)
        return usage.total, usage.free
    except OSError:
        return None


def _xdg_config_home():
    """Return the xdg dir of the user configuration"""
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )


def _get_xdg_user_dirs():
    """Return a dict of the xdg user dirs like {'DESKTOP': path, ...}"""
    home = os.path.expanduser("~")
    dirs = {"DESKTOP": os.path.join(home, "Desktop")}
    config = _xdg_config_home()
    try:
        with open(
            os.path.join(config, "user-dirs.dirs"), encoding="utf-8"
        ) as f:
            for line in f:
                line = line.strip()
                if line.startswith("XDG_") and "=" in line:
                    key, value = line.split("=", 1)
                    value = value.strip('"').replace("$HOME", home)
                    dirs[key[4:].replace("_DIR", "")] = value
    except OSError:
        pass
    return dirs


def get_special_folders():
    """Return a list of (name, path) tuples of the existing special folders"""
    folders = []
    if IS_WIN32:
        csidl_or_env = [
            ("USERPROFILE", _("User profile")),
            ("ALLUSERSPROFILE", _("All users profile")),
            (0, _("Desktop")),
            (25, _("All users desktop")),
            (5, _("Documents")),
            ("APPDATA", _("Application data")),
            ("HOMEDRIVE", _("Home drive")),
            (6, _("Favorites")),
            (19, _("Network")),
            (11, _("Start menu")),
            (8, _("Recent")),
            (34, _("History")),
            (7, _("Autostart")),
            (37, _("System directory")),
            ("TEMP", _("Temporary directory")),
            ("PROGRAMFILES", _("Programs")),
        ]
        for key, name in csidl_or_env:
            try:
                if isinstance(key, int):
                    path = shell.SHGetSpecialFolderPath(-1, key, 0)
                else:
                    path = os.environ[key]
            except Exception:
                continue
            folders.append((name, path))
        return folders

    home = os.path.expanduser("~")
    xdg = _get_xdg_user_dirs()
    candidates = [
        (_("Home"), home),
        (_("Desktop"), xdg.get("DESKTOP")),
        (_("Documents"), xdg.get("DOCUMENTS")),
        (_("Downloads"), xdg.get("DOWNLOAD")),
        (_("Pictures"), xdg.get("PICTURES")),
        (_("Application data"), _xdg_config_home()),
        (_("Temporary directory"), os.environ.get("TMPDIR") or "/tmp"),
    ]
    for name, path in candidates:
        if path and os.path.isdir(path):
            folders.append((name, path))
    return folders


# ============================================================================ #
# File operations


def is_link(path):
    """Return True if the path is a windows link (*.lnk)"""
    return IS_WIN32 and path.lower().endswith(LINK_EXT)


def strip_link_ext(name):
    """Return the name without the extension, if it is a windows link"""
    return name[: -len(LINK_EXT)] if is_link(name) else name


def get_link_target(path):
    """Return the target path of a windows link or the path itself"""
    if is_link(path):
        try:
            return winnt.Link(path).get_path()[0]
        except Exception:
            return ""
    return path


def open_path(path):
    """Open the file or dir with its associated application"""
    try:
        ospath.startfile(path)
    except OSError:
        if IS_WIN32:
            subprocess.Popen(
                ["rundll32.exe", "shell32.dll,OpenAs_RunDLL", path]
            )
        else:
            raise


def open_in_file_manager(path):
    """Open the dir in the file manager; a file will be selected"""
    if IS_WIN32:
        if os.path.isdir(path):
            subprocess.Popen(
                "explorer.exe /E, " + subprocess.list2cmdline([path])
            )
        elif os.path.isfile(path):
            subprocess.Popen(
                "explorer.exe /E, /select, " + subprocess.list2cmdline([path])
            )
    elif os.path.isdir(path):
        ospath.startfile(path)
    elif os.path.isfile(path):
        ospath.startfile(os.path.dirname(path))


def delete_paths(window, paths, allowundo=True):
    """
    Delete the paths. On windows the windows shell dialog is used, otherwise
    the user is asked and the paths are moved to the trash (if 'gio' is
    available and allowundo is True) or deleted permanently.
    window = the parent window
    paths = list of paths
    allowundo = if True, move the paths to the recycle bin/trash
    """
    if not paths:
        return
    if IS_WIN32:
        return winnt.del2recycler(*paths, allowundo=allowundo, window=window)

    use_trash = allowundo and shutil.which("gio")
    if use_trash:
        msg = _("Do you really want to move {} object(s) to the trash?")
    else:
        msg = _("Do you really want to delete {} object(s) permanently?")
    dlg = wx.MessageDialog(
        window,
        msg.format(len(paths)),
        _("Delete"),
        wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
    )
    answer = dlg.ShowModal()
    dlg.Destroy()
    if answer != wx.ID_YES:
        return

    errors = []
    if use_trash:
        result = subprocess.run(
            ["gio", "trash", "--", *paths], capture_output=True, text=True
        )
        if result.returncode:
            errors.append(result.stderr.strip())
    else:
        for path in paths:
            try:
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            except OSError as err:
                errors.append(str(err))
    if errors:
        wx.MessageBox(
            "\n".join(errors), _("Error"), wx.OK | wx.ICON_ERROR, window
        )


def can_use_shell_copy():
    """Return True if the windows shell copy dialog can be used"""
    return IS_WIN32


def insert_paths_with_shell(window, paths, folder, move=False):
    """
    Copy or move the paths to folder with the windows shell copy dialog.
    window = the parent window
    paths = list of paths
    folder = destination folder
    move = if True, move the paths, otherwise copy them
    """
    return winnt.insert2dir(*paths, dir=folder, do_move=move, window=window)


# ============================================================================ #
# File clipboard


def get_paths_from_clipbrd():
    """Return the list of paths in the clipboard"""
    if IS_WIN32:
        return winnt.get_paths_from_clipbrd()
    data = wx.FileDataObject()
    if clipboard.get_data(data):
        return list(data.GetFilenames())
    return []


def set_paths_to_clipbrd(paths, cut=False):
    """
    Set the paths to the clipboard.
    paths = list of paths
    cut = if True, the paths will be moved when inserted
    """
    if IS_WIN32:
        winnt.set_paths_to_clipbrd(paths)
        winnt.set_dropeffect_to_clipbrd(move=cut)
        return
    data = wx.FileDataObject()
    for path in paths:
        data.AddFile(path)
    clipboard.set_data(data)
    _cut_paths[:] = list(paths) if cut else []


def is_cut_in_clipbrd(paths):
    """Return True if the given clipboard paths were cut"""
    if IS_WIN32:
        return winnt.get_dropeffect_from_clipbrd() == 2
    return bool(_cut_paths) and list(paths) == _cut_paths


def reset_cut_in_clipbrd():
    """Reset the cut state after moving (posix only)"""
    _cut_paths[:] = []


# ============================================================================ #
# Icons and file types


def _art_bitmap(art_id, size):
    """Return a bitmap of the art provider in the exact size"""
    bmp = wx.ArtProvider.GetBitmap(art_id, wx.ART_LIST, wx.Size(*size))
    return _to_bitmap(bmp, size)


def _to_bitmap(icon, size):
    """Return the icon as bitmap in the exact size"""
    if isinstance(icon, wx.Icon):
        bmp = wx.Bitmap()
        bmp.CopyFromIcon(icon)
    else:
        bmp = icon
    if not bmp.IsOk():
        return wx.Bitmap(*size)
    if bmp.GetSize() != wx.Size(*size):
        img = bmp.ConvertToImage().Scale(*size, wx.IMAGE_QUALITY_HIGH)
        bmp = wx.Bitmap(img)
    return bmp


def get_base_bitmaps(size):
    """
    Return the base bitmaps of the image list in this order: folder, floppy,
    harddisk, cd, server, removable, missing drive, system folder, sort down,
    sort up, relative path.
    """
    if IS_WIN32:
        shell_icons = [3, 6, 8, 11, 9, 7, 10, 205]
        bitmaps = [
            _to_bitmap(filetype.get_shell_icon(i, tuple(size)), size)
            for i in shell_icons
        ]
    else:
        art_ids = [
            wx.ART_FOLDER,
            wx.ART_FLOPPY,
            wx.ART_HARDDISK,
            wx.ART_CDROM,
            wx.ART_HARDDISK,
            wx.ART_REMOVABLE,
            wx.ART_MISSING_IMAGE,
            wx.ART_FOLDER,
        ]
        bitmaps = [_art_bitmap(art_id, size) for art_id in art_ids]
    for art_id in (wx.ART_GO_DOWN, wx.ART_GO_UP, wx.ART_GO_DIR_UP):
        bitmaps.append(_art_bitmap(art_id, size))
    return bitmaps


def get_file_bitmap_and_type(path, size):
    """Return the bitmap and the type description of the file"""
    if IS_WIN32:
        ftype = filetype.FileTyp(path)
        icon = ftype.get_icon_from_extension(tuple(size), True)
        return _to_bitmap(icon, size), ftype.get_description()

    ext = os.path.splitext(path)[1].lower()
    description = ""
    if ext:
        ftype = wx.TheMimeTypesManager.GetFileTypeFromExtension(ext[1:])
        if ftype:
            description = ftype.GetDescription() or ""
        description = description or _("{} file").format(ext[1:].upper())
    else:
        description = _("File")
    if os.access(path, os.X_OK) and not os.path.isdir(path):
        art_id = wx.ART_EXECUTABLE_FILE
    else:
        art_id = wx.ART_NORMAL_FILE
    return _art_bitmap(art_id, size), description
