"""Descriptions, commands and icons of the file types on Windows."""

import contextlib
import os
import re
import winreg
from pathlib import Path

import pywintypes
import win32gui
import wx

from ablib import ospath, winnt
from ablib.etc import StrPath, _  # init gettext translation
from ablib.ui.scaling import SizeSpec, size_tuple

# A cache for faster reloading already touched icons
_icon_buf: dict[tuple[int | str, int, int], wx.Icon] = {}

# Module variables
SPECIAL_FILE_EXT = (".exe", ".scr", ".ico", ospath.LINK_EXT, ".dll")
SHELL_PATH = r"%SystemRoot%\system32\shell32.dll"

#: Icon path for :func:`get_shell_icon`: a file.
DEFAULT_ICON_FILE = f"{SHELL_PATH};{0}"
#: Icon path for :func:`get_shell_icon`: a folder.
DEFAULT_ICON_FOLDER = f"{SHELL_PATH};{3}"
#: Icon path for :func:`get_shell_icon`: a program.
DEFAULT_ICON_EXE = f"{SHELL_PATH};{2}"
#: Icon path for :func:`get_shell_icon`: the overlay of links.
DEFAULT_ICON_LINK = f"{SHELL_PATH};{29}"
#: Icon path for :func:`get_shell_icon`: a floppy disk drive.
DEFAULT_ICON_FLOPPY = f"{SHELL_PATH};{6}"
#: Icon path for :func:`get_shell_icon`: a local disk.
DEFAULT_ICON_DISK = f"{SHELL_PATH};{8}"
#: Icon path for :func:`get_shell_icon`: a CD drive.
DEFAULT_ICON_CD = f"{SHELL_PATH};{11}"
#: Icon path for :func:`get_shell_icon`: a network drive.
DEFAULT_ICON_SERVER = f"{SHELL_PATH};{9}"
#: Icon path for :func:`get_shell_icon`: a removable disk.
DEFAULT_ICON_USB = f"{SHELL_PATH};{7}"
#: Icon path for :func:`get_shell_icon`: a missing drive.
DEFAULT_ICON_MISSING = f"{SHELL_PATH};{10}"
#: Icon path for :func:`get_shell_icon`: a system folder.
DEFAULT_ICON_SYSTEMFOLDER = f"{SHELL_PATH};{205}"

# ============================================================================ #


class IconGenerationError(Exception):
    """Raised if an icon can't be created from its path."""


class IconPathError(Exception):
    """Raised if a file type has no valid icon path."""


# Errors of a missing or defective icon, registry entry or link
ICON_ERRORS = (
    IconGenerationError,
    IconPathError,
    LookupError,
    OSError,
    TypeError,
    ValueError,
    *winnt.WIN32_ERRORS,
)

# ============================================================================ #


def correct_invalid_icon(index: str, size: SizeSpec = (-1, -1)) -> wx.Icon:
    """Return a valid version of an invalid icon."""
    w, h = size
    for scale in (1.25, 1.5, 1.75, 2):
        # Try to get the valid icon to windows font scaling (dpi scale)
        icon = wx.Icon(
            index, wx.BITMAP_TYPE_ICO, round(w * scale), round(h * scale)
        )
        if icon.IsOk():
            return icon
    return wx.Icon(index, wx.BITMAP_TYPE_ICO)


def get_shell_icon(index: int | str, size: SizeSpec = (-1, -1)) -> wx.Icon:
    """Return a shell icon by its index or complete path."""
    key = (index, *size_tuple(size))
    if key not in _icon_buf:
        path = index if isinstance(index, str) else f"{SHELL_PATH};{index}"
        icon = wx.Icon(path, wx.BITMAP_TYPE_ICO, *size_tuple(size))
        if not icon.IsOk():
            icon = correct_invalid_icon(path, size)
        _icon_buf[key] = icon
    return _icon_buf[key]


def get_shell_bmp(index: int | str, size: SizeSpec = (-1, -1)) -> wx.Bitmap:
    """Return a shell icon as bitmap; see :func:`get_shell_icon`."""
    bitmap = wx.Bitmap()
    bitmap.CopyFromIcon(get_shell_icon(index, size))
    return bitmap


def get_folder_icon(size: SizeSpec = (-1, -1)) -> wx.Icon:
    """Return the folder icon in the size."""
    return get_shell_icon(DEFAULT_ICON_FOLDER, size)


def get_folder_bmp(size: SizeSpec = (-1, -1)) -> wx.Bitmap:
    """Return the folder icon as bitmap in the size."""
    return get_shell_bmp(DEFAULT_ICON_FOLDER, size)


# ============================================================================ #


class FileTyp:
    """File type of a file name or extension."""

    def __init__(
        self, name: StrPath, islink: bool = False, buffered: bool = False
    ) -> None:
        """Read the file type.

        :param name: File name or file extension.
        :param islink: Show the icon as link.
        :param buffered: Keep the loaded icons; faster, but needs more memory.
        """
        self.name = name = os.fspath(name)
        self.buffered = buffered

        # Specify filetyp
        ext = Path(name).suffix
        if not ext and ":" not in name:
            ext = ".{}".format(name.lstrip("*."))

        self.ext = ext.lower()
        self.islink = self.ext == ospath.LINK_EXT or islink
        self.isdir = Path(name).is_absolute() and Path(name).is_dir()

        self.mimetyp = self.__get_mime_typ()
        self.set_size()  # set default size

    def __get_mime_typ(self) -> str | None:
        """Return the registry class of the file extension, or `None`."""
        try:
            return winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, self.ext)
        except OSError:
            return None

    def __get_icon(self, path: str, w: int, h: int) -> wx.Icon:
        """Return the icon of the path in the given width and height.

        ``path`` may have an icon number, like ``path;number``. Raise
        :exc:`IconPathError` if an absolute path doesn't exist.
        """
        testpath = Path(os.path.expandvars(path.split(";")[0]))
        if testpath.is_absolute() and not testpath.exists():
            raise IconPathError(f"icon file not found: {testpath}")

        # Create icon
        if not self.buffered:
            icon = wx.Icon(path, wx.BITMAP_TYPE_ICO, w, h)
            if not icon.IsOk():
                icon = correct_invalid_icon(path, (w, h))
        else:
            name = testpath.suffix.lower()
            if name in SPECIAL_FILE_EXT:
                name = path
            key = (name, w, h)
            if key not in _icon_buf:
                icon = wx.Icon(path, wx.BITMAP_TYPE_ICO, w, h)
                if not icon.IsOk():
                    icon = correct_invalid_icon(path, (w, h))
                _icon_buf[key] = icon
            icon = _icon_buf[key]

        return icon

    def __add_icon_to_icon(self, icon1: wx.Icon, icon2: wx.Icon) -> wx.Icon:
        """Return ``icon2`` drawn over ``icon1``, in the size of ``icon1``."""
        # Convert icon1 to bitmap 1
        main_bmp = wx.Bitmap()
        main_bmp.CopyFromIcon(icon1)
        img1 = main_bmp.ConvertToImage()
        if not img1.HasAlpha():
            img1.InitAlpha()
        main_bmp = wx.Bitmap(img1)

        # Convert icon2 to bitmap 2
        linksymbol_bmp = wx.Bitmap()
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
        return icon

    # ========== #

    def set_size(self, size: SizeSpec = (-1, -1)) -> None:
        """Set the icon size."""
        self.size = size

    def get_description(self) -> str:
        """Return the description of the file type."""
        try:
            desc = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, self.mimetyp)
            if not desc:
                return (self.isdir and _("Directory")) or _("File")
            return desc
        except OSError:
            return (self.isdir and _("Directory")) or _("File")

    def get_open_command(self) -> str | None:
        """Return the command to open the file type."""
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CLASSES_ROOT,
                rf"{self.mimetyp}\shell\open\command",
            )
            _key_name, key_data, _key_type = winreg.EnumValue(key, 0)
            return key_data
        except OSError:
            return

    def get_print_command(self) -> str | None:
        """Return the command to print the file type."""
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CLASSES_ROOT,
                rf"{self.mimetyp}\shell\print\command",
            )
            _key_name, key_data, _key_type = winreg.EnumValue(key, 0)
            return key_data
        except OSError:
            return

    def get_icon_command(self) -> str | None:
        """Return the registry entry for the icon of the file type."""
        # Search to windows link file
        if self.ext == ospath.LINK_EXT:
            mslink = winnt.Link(self.name)
            path, index = mslink.get_icon_location()
            if path:
                if not path.lower().endswith(".ico"):
                    path += f";{index}"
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
            # A missing registry key just means: try the next one
            with contextlib.suppress(Exception):
                key = winreg.OpenKey(
                    winreg.HKEY_CLASSES_ROOT,
                    rf"{hkeyclass}\DefaultIcon",
                )
                _key_name, key_data, _key_type = winreg.EnumValue(key, 0)
                return key_data
        else:
            return self.get_open_command()

    def get_icon_path(self, from_iconfile: bool = False) -> str | None:
        """Return the corrected icon path of the file type, or `None`.

        ``from_iconfile`` uses an ``.ico`` file itself as its icon.
        """
        icon_path = self.get_icon_command()
        if icon_path is None:
            return
        icon_path = icon_path.replace(",", ";")
        if "%1" in icon_path:
            if self.ext in (".exe", ".scr"):
                icon_path = DEFAULT_ICON_EXE
                with contextlib.suppress(pywintypes.error):
                    if win32gui.ExtractIcon(-1, self.name, 0):
                        icon_path = f"{self.name};0"
            elif self.ext == ".ico" and from_iconfile:
                icon_path = self.name
            else:
                command = self.get_open_command()
                if command:
                    if command[0] == '"':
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

    def get_bitmap_from_extension(
        self, size: SizeSpec = (-1, -1), from_iconfile: bool = False
    ) -> wx.Bitmap:
        """Return the icon of the file type as bitmap.

        ``size`` must be given in pixels. For the rest see
        :meth:`get_icon_from_extension`.
        """
        icon = self.get_icon_from_extension(size, from_iconfile)
        bitmap = wx.Bitmap()
        bitmap.CopyFromIcon(icon)
        return bitmap

    def get_icon_from_extension(
        self, size: SizeSpec = (-1, -1), from_iconfile: bool = False
    ) -> wx.Icon:
        """Return the icon of the file type, or a default icon if there is none.

        ``from_iconfile`` uses an ``.ico`` file itself as its icon.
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

        except ICON_ERRORS:
            # Create default file icon
            icon = get_shell_icon(DEFAULT_ICON_FILE, size)
            if not icon.IsOk():
                icon = get_shell_icon(DEFAULT_ICON_FILE, (-1, -1))

        # If file is a win link, combine the icon with the special link symbol
        if self.islink:
            licon = get_shell_icon(DEFAULT_ICON_LINK, size)
            if not licon.IsOk():
                licon = get_shell_icon(DEFAULT_ICON_LINK, (-1, -1))
            icon = self.__add_icon_to_icon(icon, licon)

        return icon
