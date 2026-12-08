# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Return info to the file types on windows.
"""

import os
import re
import winreg

import win32gui
import wx

from ablib import ospath, winnt
from ablib.etc import _  # init gettext translation

# A cache for faster reloading already touched icons
_icon_buf = {}

# Module variables
SPECIAL_FILE_EXT = (".exe", ".scr", ".ico", ospath.LINK_EXT, ".dll")
SHELL_PATH = r"%SystemRoot%\system32\shell32.dll"

DEFAULT_ICON_FILE = "{};{}".format(SHELL_PATH, 0)
DEFAULT_ICON_FOLDER = "{};{}".format(SHELL_PATH, 3)
DEFAULT_ICON_EXE = "{};{}".format(SHELL_PATH, 2)
DEFAULT_ICON_LINK = "{};{}".format(SHELL_PATH, 29)
DEFAULT_ICON_FLOPPY = "{};{}".format(SHELL_PATH, 6)
DEFAULT_ICON_DISK = "{};{}".format(SHELL_PATH, 8)
DEFAULT_ICON_CD = "{};{}".format(SHELL_PATH, 11)
DEFAULT_ICON_SERVER = "{};{}".format(SHELL_PATH, 9)
DEFAULT_ICON_USB = "{};{}".format(SHELL_PATH, 7)
DEFAULT_ICON_MISSING = "{};{}".format(SHELL_PATH, 10)
DEFAULT_ICON_SYSTEMFOLDER = "{};{}".format(SHELL_PATH, 205)


def correct_invalid_icon(index, size=(-1, -1)):
    """Returns a correct version of an invalid icon"""
    w, h = size
    for scale in (1.25, 1.5, 1.75, 2):
        # Try to get the valid icon to windows font scaling (dpi scale)
        icon = wx.Icon(
            index, wx.BITMAP_TYPE_ICO, round(w * scale), round(h * scale)
        )
        if icon.IsOk():
            return icon
    return wx.Icon(index, wx.BITMAP_TYPE_ICO)


def get_shell_icon(index, size=(-1, -1)):
    """
    Returns a shell icon.
    index = icon index or complete path
    size = wanted iconsize as tuple, default is (-1, -1)
    """
    key = (index,) + size
    if key not in _icon_buf:
        if not isinstance(index, str):
            index = "{};{}".format(SHELL_PATH, index)
        icon = wx.Icon(index, wx.BITMAP_TYPE_ICO, *key[1:])
        if not icon.IsOk():
            icon = correct_invalid_icon(index, size)
        _icon_buf[key] = icon
    return _icon_buf[key]


def get_shell_bmp(index, size=(-1, -1)):
    """Returns a shell icon as bitmap. See function get_shell_icon()"""
    bitmap = wx.Bitmap(*size)
    bitmap.CopyFromIcon(get_shell_icon(index, size))
    return bitmap


def get_folder_icon(size=(-1, -1)):
    """Returns folder icon in specific size"""
    return get_shell_icon(DEFAULT_ICON_FOLDER, size)


def get_folder_bmp(size=(-1, -1)):
    """Returns folder icon as bitmap in specific size"""
    return get_shell_bmp(DEFAULT_ICON_FOLDER, size)


# ============================================================================ #


class IconGenerationError(Exception):
    pass


class IconPathError(Exception):
    pass


class FileTyp:
    def __init__(self, name, islink=False, buffered=False):
        """
        name = Filename or file extension
        islink = specified icon as link
        buffered = load icons buffered; it is faster but needs more RAM
        """
        self.name = name
        self.buffered = buffered

        # Specify filetyp
        base, ext = os.path.splitext(name)
        if not ext and ":" not in name:
            ext = ".{}".format(name.lstrip("*."))

        self.ext = ext.lower()
        self.islink = self.ext == ospath.LINK_EXT or islink
        self.isdir = os.path.isabs(name) and os.path.isdir(name)

        self.mimetyp = self.__get_mime_typ()
        self.set_size()  # set default size

    def __get_mime_typ(self):
        """Return the mimetype for the file extension (privat method)"""
        try:
            return winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, self.ext)
        except Exception:
            return None

    def __get_icon(self, path, w, h):
        """
        Return the icon from path.
        path = path to icon (also can be => path;iconnumber)
        w = widht
        h = height
        """
        testpath = os.path.expandvars(path.split(";")[0])
        if os.path.isabs(testpath) and not os.path.exists(testpath):
            raise Exception

        # Create icon
        if not self.buffered:
            icon = wx.Icon(path, wx.BITMAP_TYPE_ICO, w, h)
            if not icon.IsOk():
                icon = correct_invalid_icon(path, (w, h))
        else:
            key = os.path.splitext(testpath)[1].lower()
            if key in SPECIAL_FILE_EXT:
                key = path
            if key not in _icon_buf:
                icon = wx.Icon(path, wx.BITMAP_TYPE_ICO, w, h)
                if not icon.IsOk():
                    icon = correct_invalid_icon(path, (w, h))
                _icon_buf[key] = icon
            icon = _icon_buf[key]

        return icon

    def __add_icon_to_icon(self, icon1, icon2, w, h):
        """
        Add an icon to another icon; combine these.
        icon1 = first icon
        icon2 = second icon
        w = widht
        h = height
        """
        # Convert icon1 to bitmap 1
        main_bmp = wx.Bitmap(w, h)
        main_bmp.CopyFromIcon(icon1)
        img1 = main_bmp.ConvertToImage()
        if not img1.HasAlpha():
            img1.InitAlpha()
        main_bmp = wx.Bitmap(img1)

        # Convert icon2 to bitmap 2
        linksymbol_bmp = wx.Bitmap(w, h)
        linksymbol_bmp.CopyFromIcon(icon2)
        img2 = linksymbol_bmp.ConvertToImage()
        if not img2.HasAlpha():
            img2.InitAlpha()
        linksymbol_bmp = wx.Bitmap(img2)

        # Combine bitmaps in memory dc
        dc = wx.MemoryDC()
        dc.SelectObject(main_bmp)
        dc.DrawBitmap(linksymbol_bmp, 0, 0)
        dc.SelectObject(wx.NullBitmap)

        # Convert back to icon
        icon = wx.Icon()
        icon.CopyFromBitmap(main_bmp)
        dc.Clear()
        return icon

    # ========== #

    def set_size(self, size=(-1, -1)):
        """Set icon size"""
        self.size = size

    def get_description(self):
        """Return the description for the file extension"""
        try:
            desc = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, self.mimetyp)
            if not desc:
                return self.isdir and _("Directory") or _("File")
            return desc
        except Exception:
            return self.isdir and _("Directory") or _("File")

    def get_open_command(self):
        """Return the Open command for the file extension"""
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CLASSES_ROOT,
                r"{}\shell\open\command".format(self.mimetyp),
            )
            key_name, key_data, key_type = winreg.EnumValue(key, 0)
            return key_data
        except Exception:
            return

    def get_print_command(self):
        """Return the Print command for the file extension"""
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CLASSES_ROOT,
                r"{}\shell\print\command".format(self.mimetyp),
            )
            key_name, key_data, key_type = winreg.EnumValue(key, 0)
            return key_data
        except Exception:
            return

    def get_icon_command(self):
        """Return the icon command for the file extension"""
        # Search to windows link file
        if self.ext == ospath.LINK_EXT:
            mslink = winnt.Link(self.name)
            path, index = mslink.get_icon_location()
            if path:
                if not path.lower().endswith(".ico"):
                    path += ";{}".format(index)
                return path
            else:
                path, win32_find_data = mslink.get_path()
                if win32_find_data[0] & 16:
                    # Folder link
                    return DEFAULT_ICON_FOLDER
                else:
                    # File link
                    ft = FileTyp(path, True, self.buffered)
                    return ft.get_icon_path(True)

        # First search to file extension and than to mimetyp
        for hkeyclass in [self.ext, self.mimetyp]:
            try:
                key = winreg.OpenKey(
                    winreg.HKEY_CLASSES_ROOT,
                    r"{}\DefaultIcon".format(hkeyclass),
                )
                key_name, key_data, key_type = winreg.EnumValue(key, 0)
                return key_data
            except Exception:
                pass
        else:
            return self.get_open_command()

    def get_icon_path(self, from_iconfile=False):
        """
        Return the optimized and corrected icon path from icon command.
        from_iconfile = Load icon from iconfile too
        """
        icon_path = self.get_icon_command()
        if icon_path is None:
            return
        icon_path = icon_path.replace(",", ";")
        if "%1" in icon_path:
            if self.ext in (".exe", ".scr"):
                try:
                    if win32gui.ExtractIcon(-1, self.name, 0):
                        icon_path = "{};0".format(self.name)
                    else:
                        raise Exception
                except Exception:
                    icon_path = DEFAULT_ICON_EXE
            elif self.ext == ".ico" and from_iconfile:
                icon_path = self.name
            else:
                command = self.get_open_command()
                if command:
                    if '"' == command[0]:
                        icon_path = re.findall('^"(.+?)"', command)[0]
                    else:
                        icon_path = command.split(" ")[0]

                    icon_path = icon_path.replace("%1", self.name) + ";0"
                else:
                    return

        if icon_path.startswith(("'", '"')):
            icon_path = icon_path.replace("'", "").replace('"', "")
        icon_path = os.path.normcase(icon_path)
        if icon_path.startswith(r"c:\winnt"):  # correct old winnt paths!
            icon_path = os.path.expandvars("%SystemRoot%") + icon_path[8:]
        return icon_path

    def get_bitmap_from_extension(self, size=(-1, -1), from_iconfile=False):
        """
        Return the bitmap connected with the file extension
        size = Wanted iconsize as tuple, default is (-1, -1).
               If not exist DEFAULT_ICON_FILE is return
        from_iconfile = Load icon from iconfile too
        """
        icon = self.get_icon_from_extension(size, from_iconfile)
        bitmap = wx.Bitmap(size[0], size[1])
        bitmap.CopyFromIcon(icon)
        return bitmap

    def get_icon_from_extension(self, size=(-1, -1), from_iconfile=False):
        """
        Return the icon connected with the file extension
        size = Wanted iconsize as tuple, default is (-1, -1).
               If not exist DEFAULT_ICON_FILE is return
        from_iconfile = Load icon from iconfile too
        """
        self.set_size(size)
        w, h = size
        try:
            # Get folder icon
            if self.isdir:
                return get_folder_icon(size)

            # Get iconpath
            icon_path = self.get_icon_path(from_iconfile)

            # Create icon
            if icon_path:
                icon = self.__get_icon(icon_path, w, h)
                if not icon.IsOk():
                    raise IconGenerationError("invalid icon result")
            else:
                raise IconPathError("invalid path, no icon found")

        except Exception:
            # Create default file icon
            icon = get_shell_icon(DEFAULT_ICON_FILE, size)
            if not icon.IsOk():
                icon = get_shell_icon(DEFAULT_ICON_FILE, (-1, -1))

        # If file is a win link, combine the icon with the special link symbol
        if self.islink:
            licon = get_shell_icon(DEFAULT_ICON_LINK, size)
            if not licon.IsOk():
                licon = get_shell_icon(DEFAULT_ICON_LINK, (-1, -1))
            icon = self.__add_icon_to_icon(icon, licon, w, h)

        return icon
