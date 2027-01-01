"""Tests for :mod:`ablib.ui.imglib`."""

import base64
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
import wx

import ablib
from ablib.ui import imglib
from tests.conftest import zip_package

PNG_NAME = "fictional-png"
SRCDIR = Path(ablib.__file__).parent
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"/>'
SUBDIR_SVG = SVG.replace(b"16", b"32")
RECURSIVE_NAMES = ["a.b", "b", "bar/b", "bar/deep/d.e", "c"]


@pytest.fixture
def png(wx_app: wx.App, tmp_path: Path) -> Iterator[str]:
    """Add a PNG image to the catalog and remove it afterwards."""
    path = tmp_path / "image.png"
    wx.Image(4, 4).SaveFile(str(path), wx.BITMAP_TYPE_PNG)
    imglib._self.add(PNG_NAME, base64.b64encode(path.read_bytes()))
    yield PNG_NAME
    del imglib._self.catalog[PNG_NAME]
    for key in [key for key in imglib._self._bundles if key[0] == PNG_NAME]:
        del imglib._self._bundles[key]


@pytest.fixture
def package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Create an importable package with images."""
    name = "fictional_app"
    images = tmp_path / name / "resources" / "images"
    (images / "bar" / "deep").mkdir(parents=True)
    (tmp_path / name / "__init__.py").touch()
    for filename in ("b.svg", "a.b.svg", "c.svg", "bar/deep/d.e.svg"):
        (images / filename).write_bytes(SVG)
    (images / "bar" / "b.svg").write_bytes(SUBDIR_SVG)
    monkeypatch.syspath_prepend(tmp_path)
    monkeypatch.delitem(sys.modules, name, raising=False)
    return name


def test_library_of_a_package(package: str) -> None:
    library = imglib.ImageLibrary(package)
    assert list(library.catalog) == ["a.b", "b", "c"]
    assert [library.pos(name) for name in library.catalog] == [0, 1, 2]
    assert library.data("b") == SVG


def test_recursive_pattern(package: str) -> None:
    library = imglib.ImageLibrary(package, pattern="**/*.svg")
    assert list(library.catalog) == RECURSIVE_NAMES
    assert [library.pos(name) for name in library.catalog] == [0, 1, 2, 3, 4]


@pytest.mark.parametrize(
    ("pattern", "names"),
    [
        ("*.svg", ["a.b", "b", "c"]),
        ("*.png", ["photo"]),
        ("bar/*.svg", ["bar/b"]),
        ("*.gif", []),
    ],
)
def test_pattern_selects_files(
    package: str, tmp_path: Path, pattern: str, names: list[str]
) -> None:
    images = tmp_path / package / "resources" / "images"
    (images / "photo.png").touch()
    library = imglib.ImageLibrary(package, pattern=pattern)
    assert list(library.catalog) == names


def test_refresh_reads_the_files_again(package: str, tmp_path: Path) -> None:
    images = tmp_path / package / "resources" / "images"
    library = imglib.ImageLibrary(package)
    library.refresh()  # nothing read yet
    library.add("added", base64.b64encode(SVG))
    (images / "c.svg").unlink()
    (images / "new.svg").write_bytes(SVG)
    assert list(library.catalog) == ["a.b", "b", "c", "added"]
    library.refresh()
    assert list(library.catalog) == ["a.b", "b", "new"]


def test_refresh_shows_the_changed_image(
    wx_app: wx.App, package: str, tmp_path: Path
) -> None:
    path = tmp_path / package / "resources" / "images" / "photo.png"
    wx.Image(4, 4).SaveFile(str(path), wx.BITMAP_TYPE_PNG)
    library = imglib.ImageLibrary(package, pattern="*.png")
    assert library.bundle("photo").GetDefaultSize() == wx.Size(4, 4)
    wx.Image(8, 8).SaveFile(str(path), wx.BITMAP_TYPE_PNG)
    library.refresh()
    assert library.bundle("photo").GetDefaultSize() == wx.Size(8, 8)


def test_equal_file_names_in_subfolders(package: str) -> None:
    library = imglib.ImageLibrary(package, pattern="**/*.svg")
    assert library.data("b") == SVG
    assert library.data("bar/b") == SUBDIR_SVG


def test_recursive_pattern_in_zipped_package(
    package: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "lib").mkdir()
    (tmp_path / package).rename(tmp_path / "lib" / package)
    archive = shutil.make_archive(
        str(tmp_path / "library"), "zip", tmp_path / "lib"
    )
    monkeypatch.syspath_prepend(archive)
    library = imglib.ImageLibrary(package, pattern="**/*.svg")
    assert list(library.catalog) == RECURSIVE_NAMES
    assert library.data("bar/b") == SUBDIR_SVG


def test_libraries_are_independent(package: str) -> None:
    library = imglib.ImageLibrary(package)
    library.add("new", base64.b64encode(SVG))
    assert "new" not in imglib.ImageLibrary(package).catalog
    assert "new" not in imglib._self.catalog


def test_missing_image_dir(package: str) -> None:
    with pytest.raises(FileNotFoundError):
        _ = imglib.ImageLibrary(package, "missing").catalog


def test_missing_image_dir_in_zipped_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = tmp_path / "library.zip"
    with zipfile.ZipFile(archive, "w") as fzip:
        fzip.writestr("fictional_zipped_app/__init__.py", "")
    monkeypatch.syspath_prepend(archive)
    with pytest.raises(FileNotFoundError):
        _ = imglib.ImageLibrary("fictional_zipped_app").catalog


@pytest.mark.parametrize("name", list(imglib._self.catalog))
def test_own_icons_are_valid(wx_app: wx.App, name: str) -> None:
    assert imglib._self.bmp(name).IsOk()
    assert imglib._self.bmp(name, disabled=True).IsOk()


def test_conversions(wx_app: wx.App) -> None:
    name = next(iter(imglib._self.catalog))
    assert imglib._self.img(name).IsOk()
    assert imglib._self.icon(name).IsOk()
    assert imglib._self.wximagelist().GetImageCount() == 2 * len(
        imglib._self.catalog
    )


def test_own_icons_of_zipped_package(tmp_path: Path) -> None:
    # Like a frozen app with 'zip_includes'
    archive = tmp_path / "library.zip"
    zip_package(archive, SRCDIR, "resources")
    images = SRCDIR / "resources" / "images"
    with zipfile.ZipFile(archive, "a", strict_timestamps=False) as fzip:
        for path in images.rglob("*"):
            fzip.write(path, path.relative_to(SRCDIR.parent).as_posix())
    code = (
        f"import sys; sys.path.insert(0, {str(archive)!r});"
        "from ablib.ui import imglib;"
        "assert '.zip' in imglib.__file__;"
        "assert 'catalog' not in vars(imglib._self), 'read on import';"
        "print(*imglib._self.catalog)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.split() == list(imglib._self.catalog)


def test_svg_bundle_is_cached(wx_app: wx.App) -> None:
    name = next(iter(imglib._self.catalog))
    assert imglib._self.bundle(name).IsOk()
    assert imglib._self.bundle(name) is imglib._self.bundle(name)


def test_png_bundle(png: str) -> None:
    assert imglib._self.bmp(png).IsOk()


@pytest.mark.parametrize("scale", [1, 1.25, 1.5, 1.75, 2, 2.5, 3])
def test_disabled_bundle_has_the_enabled_size(
    wx_app: wx.App, scale: float
) -> None:
    name = next(iter(imglib._self.catalog))
    enabled, disabled = (
        imglib._self.bundle(name, state).GetPreferredBitmapSizeAtScale(scale)
        for state in (False, True)
    )
    assert disabled == enabled


@pytest.mark.parametrize("disabled", [False, True])
def test_bundle_has_the_base_size(wx_app: wx.App, disabled: bool) -> None:
    name = next(iter(imglib._self.catalog))
    for base in (16, 24):
        bundle = imglib._self.bundle(name, disabled, base=base)
        assert bundle.GetDefaultSize() == imglib.scaling.icon_size(base)


def test_add_keeps_position(png: str) -> None:
    index = imglib._self.pos(png)
    imglib._self.add(png, imglib._self.catalog[png][1])
    assert imglib._self.pos(png) == index
    assert imglib._self.pos(png, disabled=True) == index + len(
        imglib._self.catalog
    )


def test_add_shows_the_replaced_image(png: str, tmp_path: Path) -> None:
    assert imglib._self.bundle(png).GetDefaultSize() == wx.Size(4, 4)
    path = tmp_path / "new.png"
    wx.Image(8, 8).SaveFile(str(path), wx.BITMAP_TYPE_PNG)
    imglib._self.add(png, base64.b64encode(path.read_bytes()))
    assert imglib._self.bundle(png).GetDefaultSize() == wx.Size(8, 8)
