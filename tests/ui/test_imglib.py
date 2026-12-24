"""Tests for the generated module :mod:`ablib.ui.imglib`."""

import base64
from collections.abc import Iterator
from pathlib import Path

import pytest
import wx

from ablib.ui import imglib

PNG_NAME = "fictional-png"


@pytest.fixture
def png(wx_app: wx.App, tmp_path: Path) -> Iterator[str]:
    """Add a PNG image to the catalog and remove it afterwards."""
    path = tmp_path / "image.png"
    wx.Image(4, 4).SaveFile(str(path), wx.BITMAP_TYPE_PNG)
    imglib.add(PNG_NAME, base64.b64encode(path.read_bytes()))
    yield PNG_NAME
    del imglib.catalog[PNG_NAME]
    for key in [key for key in imglib._bundles if key[0] == PNG_NAME]:
        del imglib._bundles[key]


def test_svg_bundle_is_cached(wx_app: wx.App) -> None:
    name = next(iter(imglib.catalog))
    assert imglib.bundle(name).IsOk()
    assert imglib.bundle(name) is imglib.bundle(name)


def test_png_bundle(png: str) -> None:
    assert imglib.bmp(png).IsOk()


def test_disabled_bundle_has_both_scales(wx_app: wx.App) -> None:
    name = next(iter(imglib.catalog))
    width, height = imglib.size().Get()
    double = wx.Size(2 * width, 2 * height)
    bitmap = imglib.bundle(name, disabled=True).GetBitmap(double)
    assert bitmap.GetSize() == double


def test_add_keeps_position(png: str) -> None:
    index = imglib.pos(png)
    imglib.add(png, imglib.catalog[png][1])
    assert imglib.pos(png) == index
    assert imglib.pos(png, disabled=True) == index + len(imglib.catalog)


def test_add_shows_the_replaced_image(png: str, tmp_path: Path) -> None:
    assert imglib.bundle(png).GetDefaultSize() == wx.Size(4, 4)
    path = tmp_path / "new.png"
    wx.Image(8, 8).SaveFile(str(path), wx.BITMAP_TYPE_PNG)
    imglib.add(png, base64.b64encode(path.read_bytes()))
    assert imglib.bundle(png).GetDefaultSize() == wx.Size(8, 8)
