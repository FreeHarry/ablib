"""Bitmap helpers for wxPython.

Art provider bitmaps and icons in exact sizes, the base and file bitmaps of
path lists and a panel showing a bitmap. On Windows the shell icons are
used, on other platforms the wx art provider.
"""

import os
from pathlib import Path

import wx

from ablib import ospath
from ablib.etc import StrPath, _  # init gettext translation
from ablib.ui.scaling import SizeSpec, size_tuple

if ospath.IS_WIN32:
    from ablib.ui import filetype

# ============================================================================ #
# Conversion


def to_bitmap(icon: wx.Icon | wx.Bitmap, size: SizeSpec) -> wx.Bitmap:
    """Return the icon or bitmap as bitmap in the exact size, scaled if needed.

    An invalid icon results in an empty bitmap.
    """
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


def art_bitmap(art_id: str, size: SizeSpec) -> wx.Bitmap:
    """Return a bitmap of the art provider in the exact size."""
    bmp = wx.ArtProvider.GetBitmap(art_id, wx.ART_LIST, wx.Size(*size))
    return to_bitmap(bmp, size)


# ============================================================================ #
# Bitmaps of paths


def get_base_bitmaps(size: SizeSpec) -> list[wx.Bitmap]:
    """Return the base bitmaps of a path image list.

    Order: folder, floppy, hard disk, CD, server, removable, missing drive,
    system folder, sort down, sort up, relative path.
    """
    if ospath.IS_WIN32:
        shell_icons = [3, 6, 8, 11, 9, 7, 10, 205]
        bitmaps = [
            to_bitmap(filetype.get_shell_icon(i, size_tuple(size)), size)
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
        bitmaps = [art_bitmap(art_id, size) for art_id in art_ids]
    for art_id in (wx.ART_GO_DOWN, wx.ART_GO_UP, wx.ART_GO_DIR_UP):
        bitmaps.append(art_bitmap(art_id, size))
    return bitmaps


def get_file_bitmap_and_type(
    path: StrPath, size: SizeSpec
) -> tuple[wx.Bitmap, str]:
    """Return the bitmap and the type description of the file."""
    if ospath.IS_WIN32:
        ftype = filetype.FileTyp(path)
        icon = ftype.get_icon_from_extension(size_tuple(size), True)
        return to_bitmap(icon, size), ftype.get_description()

    ext = Path(path).suffix.lower()
    if ext:
        ftype = wx.TheMimeTypesManager.GetFileTypeFromExtension(ext[1:])
        description = (ftype.GetDescription() if ftype else "") or ""
        description = description or _("{} file").format(ext[1:].upper())
    else:
        description = _("File")
    if os.access(path, os.X_OK) and not Path(path).is_dir():
        art_id = wx.ART_EXECUTABLE_FILE
    else:
        art_id = wx.ART_NORMAL_FILE
    return art_bitmap(art_id, size), description


# ============================================================================ #
# Widgets


class BitmapPanel(wx.Panel):
    def __init__(
        self, parent: wx.Window, bmp: wx.Bitmap | str = wx.ART_INFORMATION
    ) -> None:
        """Panel showing a bitmap, e.g. the icon of a dialog.

        :param parent: Parent window.
        :param bmp: A wx.Bitmap or an art id (wx.ART_*), shown in 32x32 (dip).
        """
        super().__init__(parent, -1)

        if not isinstance(bmp, wx.Bitmap):
            bmp = wx.ArtProvider.GetBitmap(
                bmp, wx.ART_OTHER, self.FromDIP(wx.Size(32, 32))
            )
        self.bmp1 = wx.StaticBitmap(self, -1, bmp, size=bmp.GetSize())

        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.bmp1, 0, wx.EXPAND)
        self.SetSizer(sizer)
