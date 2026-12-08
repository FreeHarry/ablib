# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Data objects of the path dialog: the information of a dir, a file or a drive
and a buffer for the icons and file types.

Integrated from the predecessor library hhlib (package hhPathDialog).
"""

import os
import shutil
import stat
import time

import wx

from ablib import ospath
from ablib.etc import _  # init gettext translation
from ablib.img import wxbmp

if ospath.IS_WIN32:
    from ablib import winnt

# Object ids (class PathInfo and DriveInfo)
OBJ_DIR = 0
OBJ_FILE = 1
OBJ_LINK = 2
OBJ_RELATIVE = 3

# Image ids of the base images (see ablib.img.wxbmp.get_base_bitmaps)
IMG_FOLDER = 0
IMG_FLOPPY = 1
IMG_HARDDISK = 2
IMG_CDROM = 3
IMG_SERVER = 4
IMG_REMOVABLE = 5
IMG_MISSING = 6
IMG_SYSTEM_FOLDER = 7
IMG_SORT_DOWN = 8
IMG_SORT_UP = 9
IMG_RELATIVE = 10

# Bit of the attribute 'cut' of a PathInfo: the path was cut to the clipboard
CUT_STATE = 2

# Letters of the shown file attributes
ATTR_CHARS = (
    ("R", stat.FILE_ATTRIBUTE_READONLY),
    ("H", stat.FILE_ATTRIBUTE_HIDDEN),
    ("S", stat.FILE_ATTRIBUTE_SYSTEM),
    ("A", stat.FILE_ATTRIBUTE_ARCHIVE),
    ("T", stat.FILE_ATTRIBUTE_TEMPORARY),
    ("C", stat.FILE_ATTRIBUTE_COMPRESSED),
    ("O", stat.FILE_ATTRIBUTE_OFFLINE),
)

# Module data buffer
_imgl = {}
_ftypes = {}

# ============================================================================ #


def get_attr_bits(name, st):
    """
    Return the file attributes as bits (stat.FILE_ATTRIBUTE_*). On posix
    they are built from the file mode: hidden (dot files), read only and
    directory.
    name = the file name
    st = the os.stat_result of the file
    """
    if hasattr(st, "st_file_attributes"):
        return st.st_file_attributes
    bits = 0
    if stat.S_ISDIR(st.st_mode):
        bits |= stat.FILE_ATTRIBUTE_DIRECTORY
    if name.startswith("."):
        bits |= stat.FILE_ATTRIBUTE_HIDDEN
    if not st.st_mode & stat.S_IWUSR:
        bits |= stat.FILE_ATTRIBUTE_READONLY
    return bits


def get_attr_chars(bits):
    """Return the file attributes as letters (see ATTR_CHARS)"""
    return "".join(char for char, bit in ATTR_CHARS if bits & bit)


def get_time_str(sec):
    """Return the time string of the given seconds since the epoch"""
    try:
        return time.strftime("%x %H:%M", time.localtime(int(sec)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


# ============================================================================ #


class DataBuffer:
    def __init__(self, size=(16, 16)):
        """
        Hold the icon and file type data, as long as the module exists.
        size = the current icon size
        """
        self.size = tuple(size)

    # ========== #

    def set_size(self, size):
        """Set the current icon size"""
        self.size = tuple(size)

    def get_imglist(self, size=None):
        """Return the image list of the given size"""
        size = tuple(size or self.size)
        if size not in _imgl:
            imgl = wx.ImageList(*size)
            for bmp in wxbmp.get_base_bitmaps(size):
                imgl.Add(bmp)
            _imgl[size] = imgl
        return _imgl[size]

    def get_icon_and_ftype(self, path, size=None):
        """Return the file type description and the image id of the file"""
        size = tuple(size or self.size)
        ftypes = _ftypes.setdefault(size, {})

        fext = os.path.splitext(path)[1].lower()
        if fext in (".exe", ".scr", ".ico", ospath.LINK_EXT) or not fext:
            fext = path
        if fext not in ftypes:
            bmp, typ = wxbmp.get_file_bitmap_and_type(path, size)
            index = self.get_imglist(size).Add(bmp)
            ftypes[fext] = (typ, index)
        return ftypes[fext]


# ============================================================================ #


class PathInfo:
    def __init__(self, curdir, name, st, buf):
        """
        Present the path data of a dir or file.
        curdir = the parent dir
        name = the base name
        st = the os.stat_result of the path
        buf = the DataBuffer
        """
        self.buf = buf
        self.base = name
        self.path = os.path.join(curdir, name)

        # Dir and File
        self.ctime_sec = getattr(st, "st_birthtime", st.st_ctime)
        self.atime_sec = st.st_atime
        self.mtime_sec = st.st_mtime
        self.size_i = st.st_size
        self.attr_bit = get_attr_bits(name, st)

        # Dir
        if self.attr_bit & stat.FILE_ATTRIBUTE_DIRECTORY:
            self.iId = IMG_FOLDER
            self.typ = _("Folder")
            self.size = ""
            self.size_i = 0
            self.objType = OBJ_DIR
        # File
        else:
            self.objType = OBJ_FILE
            if ospath.is_link(self.path):
                self.objType = OBJ_LINK

    @classmethod
    def from_path(cls, path, buf):
        """Create the path info of the given path"""
        path = os.path.normpath(path)
        curdir, name = os.path.split(path)
        try:
            st = os.stat(path)
        except OSError:
            st = os.lstat(path)
        return cls(curdir, name or path, st, buf)

    # ========== #

    def get(self, name, default=None):
        """Return the attribute value; some values are created lazily"""
        if name not in self.__dict__:
            if name in ["typ", "iId"]:
                typ, index = self.buf.get_icon_and_ftype(self.path)
                self.__dict__["typ"] = typ
                self.__dict__["iId"] = index
            elif name == "size":
                self.__dict__[name] = ospath.kb(self.size_i)
            elif name == "attr":
                self.__dict__[name] = get_attr_chars(self.attr_bit)
            elif name in ["mtime", "ctime", "atime"]:
                value = get_time_str(self.__dict__[name + "_sec"])
                self.__dict__[name] = value
            elif name == "lpath":
                if ospath.IS_WIN32:
                    self.__dict__[name] = winnt.get_link_target(self.path)
                else:
                    self.__dict__[name] = self.path
        return self.__dict__.get(name, default)

    def get_icon(self):
        """Return the image id"""
        if self.isdir():
            return IMG_FOLDER
        return self.buf.get_icon_and_ftype(self.path)[1]

    def isdir(self):
        """Return True if it is a dir"""
        return self.objType == OBJ_DIR

    def rename(self, newbase):
        """
        Rename the path. Returns an error message if it failed.
        newbase = the new base name
        """
        dname = os.path.dirname(self.path)
        if self.objType == OBJ_LINK:
            newbase += ospath.LINK_EXT
        newpath = os.path.join(dname, newbase)
        try:
            # os.rename replaces an existing file on posix; only a change of
            # the case on a case-insensitive file system is the same object
            if os.path.lexists(newpath) and not os.path.samestat(
                os.lstat(self.path), os.lstat(newpath)
            ):
                return _("The object '{}' already exists!").format(newbase)
            os.rename(self.path, newpath)
        except OSError as err:
            return str(err)
        self.path = newpath
        self.base = newbase
        if not self.isdir():  # the type and icon depend on the name
            self.typ, self.iId = self.buf.get_icon_and_ftype(self.path)


# ============================================================================ #


class DriveInfo:
    def __init__(self, path, kind):
        """
        Present the drive data.
        path = the drive path (or mount point)
        kind = the drive kind (see ablib.ospath.DRIVE_*)
        """
        self.path = path
        self.objType = OBJ_DIR

        self.typ, self.iId = {
            ospath.DRIVE_FLOPPY: (_("Floppy disk drive"), IMG_FLOPPY),
            ospath.DRIVE_REMOVABLE: (_("Removable disk"), IMG_REMOVABLE),
            ospath.DRIVE_FIXED: (_("Local disk"), IMG_HARDDISK),
            ospath.DRIVE_REMOTE: (_("Network drive"), IMG_SERVER),
            ospath.DRIVE_CDROM: (_("CD drive"), IMG_CDROM),
        }.get(kind, (_("Unknown device"), IMG_MISSING))

        usage = None
        if kind != ospath.DRIVE_FLOPPY and os.path.exists(self.path):
            try:
                usage = shutil.disk_usage(self.path)
            except OSError:
                pass
        if usage:
            self.tsize_i, self.fsize_i = usage.total, usage.free
            self.asize_i = self.tsize_i - self.fsize_i
            volume = ospath.get_volume_name(self.path)
            self.base = "{} ({})".format(self.path, volume)
            self.tsize = ospath.ab(self.tsize_i)
            self.fsize = ospath.ab(self.fsize_i)
            self.asize = ospath.ab(self.asize_i)
        else:
            self.base = "{} ()".format(self.path)
            self.fsize_i, self.tsize_i, self.asize_i = 0, 0, 0
            self.fsize, self.tsize, self.asize = "", "", ""

    # ========== #

    def get(self, name, default=None):
        """Return the attribute value"""
        return self.__dict__.get(name, default)

    def get_icon(self):
        """Return the image id"""
        return self.iId

    def isdir(self):
        """Return True if it is a dir"""
        return self.objType == OBJ_DIR
