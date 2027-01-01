"""Package images as wx bitmap bundles, bitmaps, icons and image lists.

An app creates one :class:`ImageLibrary` for its own images.
"""

import base64
import functools
import io
from collections.abc import Iterator
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import PurePosixPath
from typing import Any, cast

import wx

from ablib.ui import scaling

# Neutral outline colour of the SVG data, lightened on dark themes
OUTLINE_COLOR = b"#444445"
OUTLINE_COLOR_DARK = b"#d0d0d0"

# Display scales with an own bitmap of a disabled image
DISABLED_SCALES = (1, 1.25, 1.5, 1.75, 2, 2.5, 3)

# ============================================================================ #
# Library


def _find_files(
    folder: Traversable, prefix: str = ""
) -> Iterator[tuple[PurePosixPath, Traversable]]:
    """Yield all files with their path relative to the top folder."""
    for item in folder.iterdir():
        path = prefix + item.name
        if item.is_file():
            yield PurePosixPath(path), item
        elif item.is_dir():
            yield from _find_files(item, f"{path}/")


class ImageLibrary:
    """The images of a package directory, e.g. SVG or PNG files.

    ``subdir`` is relative to the package. The images are named like their files
    without extension and sorted by file name. This works for zipped packages,
    too. The files are read when an image is first needed.

    ``pattern`` is a case-sensitive glob pattern relative to ``subdir``, as in
    :meth:`pathlib.PurePath.full_match`; ``**/*.svg`` includes all subfolders.
    Their images are named by the path relative to ``subdir``, always with
    slashes, e.g. ``toolbar/open``.
    """

    def __init__(
        self,
        package: str,
        subdir: str = "resources/images",
        *,
        pattern: str = "*.svg",
    ) -> None:
        self._package = package
        self._subdir = subdir
        self._pattern = pattern
        self._bundles: dict[tuple[str, bool, bool, int], wx.BitmapBundle] = {}

    # ========== #

    @functools.cached_property
    def catalog(self) -> dict[str, list[Any]]:
        """The images as ``{name: [position, base64 data]}``.

        Raise :exc:`FileNotFoundError` if the image directory is missing, e.g.
        in a frozen app without the package's data files.
        """
        folder = resources.files(self._package).joinpath(self._subdir)
        if not folder.is_dir():  # zipped packages would raise ValueError
            raise FileNotFoundError(
                f"No image directory '{self._subdir}' in '{self._package}'!"
            )
        files = sorted(_find_files(folder), key=lambda item: str(item[0]))
        images = {
            str(path.with_suffix("")): base64.b64encode(file.read_bytes())
            for path, file in files
            if path.full_match(self._pattern)
        }
        return {
            name: [i, data] for i, (name, data) in enumerate(images.items())
        }

    def refresh(self) -> None:
        """Read the image files again when an image is next needed.

        Images from :meth:`add` are dropped. The positions may change, so
        recreate image lists.
        """
        self.__dict__.pop("catalog", None)
        self._bundles.clear()

    def add(self, name: str, data: bytes) -> None:
        """Add an image as base64 data; a replaced image keeps its position."""
        catalog = self.catalog
        index = catalog[name][0] if name in catalog else len(catalog)
        catalog[name] = [index, data]
        for key in [key for key in self._bundles if key[0] == name]:
            del self._bundles[key]  # shows the replaced image

    def size(self) -> wx.Size:
        """Return the icon size in DIP, which fits to the system font."""
        return scaling.icon_size()

    def data(self, name: str) -> bytes:
        """Return the decoded image data."""
        return base64.b64decode(self.catalog[name][1])

    def pos(self, name: str, disabled: bool = False) -> int:
        """Return the index in :meth:`bundles`; disabled images come last."""
        index = self.catalog[name][0]
        if disabled:
            index += len(self.catalog)
        return index

    def bundle(
        self,
        name: str,
        disabled: bool = False,
        *,
        base: int = scaling.ICON_BASE,
    ) -> wx.BitmapBundle:
        """Return the image as bitmap bundle, cached per system theme.

        ``base`` is the edge length of an SVG image at 96 dpi, e.g. 24 for a
        toolbar (see :func:`ablib.ui.scaling.icon_size`).
        """
        is_dark = wx.SystemSettings.GetAppearance().IsDark()
        key = (name, disabled, is_dark, base)
        if key not in self._bundles:
            size = scaling.icon_size(base)
            imgdata = self.data(name)
            is_svg = imgdata.lstrip().startswith((b"<svg", b"<?xml"))
            if is_svg and is_dark:
                imgdata = imgdata.replace(OUTLINE_COLOR, OUTLINE_COLOR_DARK)
            # wx reads any Python file object as InputStream
            stream = cast("wx.InputStream", io.BytesIO(imgdata))
            if is_svg:
                result = wx.BitmapBundle.FromSVG(stream, size)
            else:
                result = wx.BitmapBundle.FromImage(wx.Image(stream))
            if disabled:
                brightness = 90 if is_dark else 255
                width, height = size.Get()
                result = wx.BitmapBundle.FromBitmaps(
                    [
                        wx.Bitmap(
                            result.GetBitmap(
                                wx.Size(round(width * f), round(height * f))
                            )
                            .ConvertToImage()
                            .ConvertToDisabled(brightness)
                        )
                        for f in DISABLED_SCALES
                    ]
                )
            self._bundles[key] = result
        return self._bundles[key]

    def bundles(self) -> list[wx.BitmapBundle]:
        """Return all bundles in the order of :meth:`pos`."""
        return [
            self.bundle(name, d) for d in (False, True) for name in self.catalog
        ]

    def wximagelist(self) -> wx.ImageList:
        """Return an image list of all bitmaps in the order of :meth:`pos`."""
        imagelist = wx.ImageList(*self.size())
        for item in self.bundles():
            imagelist.Add(item.GetBitmap(self.size()))
        return imagelist

    def bmp(self, name: str, disabled: bool = False) -> wx.Bitmap:
        """Return the image as bitmap in icon size."""
        return self.bundle(name, disabled).GetBitmap(self.size())

    def img(self, name: str, disabled: bool = False) -> wx.Image:
        """Return the image as wx image in icon size."""
        return self.bmp(name, disabled).ConvertToImage()

    def icon(self, name: str, disabled: bool = False) -> wx.Icon:
        """Return the image as icon in icon size."""
        result = wx.Icon()
        result.CopyFromBitmap(self.bmp(name, disabled))
        return result


# ============================================================================ #
# Own icons

# Only for the dialogs of ablib; apps create their own library
_self = ImageLibrary("ablib")
