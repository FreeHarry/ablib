"""The screenshots of the documentation match the documented objects."""

import importlib.util
import inspect
import pkgutil
import shutil
import subprocess
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "docs/source/images/ui"


@pytest.fixture(scope="module")
def script() -> types.ModuleType:
    """Return the script that takes the screenshots."""
    pytest.importorskip("wx")
    path = ROOT / "dev/scripts/screenshots.py"
    spec = importlib.util.spec_from_file_location("screenshots", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_names_are_objects(script: types.ModuleType) -> None:
    for name in script.PARTS:
        obj = pkgutil.resolve_name(name)
        assert f"{obj.__module__}.{obj.__qualname__}" == name


def test_each_window_has_an_image(script: types.ModuleType) -> None:
    wx = pytest.importorskip("wx")
    ui = importlib.import_module("ablib.ui")
    windows = set()
    for info in pkgutil.walk_packages(ui.__path__, "ablib.ui."):
        if info.name == "ablib.ui.filetype":
            continue  # only on Windows; it has no windows
        module = importlib.import_module(info.name)
        windows |= {
            f"{info.name}.{name}"
            for name, cls in inspect.getmembers(module, inspect.isclass)
            if issubclass(cls, wx.Window)
            and cls.__module__ == info.name
            and not name.startswith("_")
        }
    inner = set(script.INNER_PARTS)
    assert not windows - set(script.PARTS) - inner, "without an image"
    assert inner <= windows
    assert not inner & set(script.PARTS)


def test_each_part_has_its_images(script: types.ModuleType) -> None:
    expected = {
        f"{name}-{theme}.png"
        for name in script.PARTS
        for theme in script.THEMES
    }
    assert {path.name for path in IMAGES.iterdir()} == expected


def test_unknown_name_is_a_usage_error(
    script: types.ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("sys.argv", ["screenshots.py", "ablib.ui.missing"])
    with pytest.raises(SystemExit, match="2"):
        script.main()
    assert "ablib.ui.missing" in capsys.readouterr().err


def test_missing_tools_are_named(
    script: types.ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("sys.argv", ["screenshots.py"])
    monkeypatch.setattr(script.shutil, "which", lambda tool: None)
    assert script.main() == 1
    assert "xfwm4" in capsys.readouterr().err


@pytest.mark.skipif(not shutil.which("magick"), reason="needs ImageMagick")
@pytest.mark.parametrize(
    ("size", "color", "expected"),
    [
        ("20x10", "rgb(100,100,100)", False),
        ("20x10", "rgb(101,100,100)", False),
        ("20x10", "rgb(110,100,100)", True),
        ("10x20", "rgb(100,100,100)", True),
    ],
)
def test_only_visible_differences_count(
    script: types.ModuleType,
    tmp_path: Path,
    size: str,
    color: str,
    expected: bool,
) -> None:
    old, new = tmp_path / "old.png", tmp_path / "new.png"
    cmd = ["magick", "-size", "20x10", "xc:rgb(100,100,100)", str(old)]
    subprocess.run(cmd, check=True)
    cmd = ["magick", "-size", size, f"xc:{color}", str(new)]
    subprocess.run(cmd, check=True)
    assert script._differs(new, old) is expected
    assert script._differs(new, tmp_path / "missing.png")


@pytest.mark.parametrize(
    ("old", "takes", "changed"),
    [
        (b"a", [b"a"], False),
        (b"a", [b"b", b"a"], False),  # random variation
        (b"a", [b"b", b"b", b"b"], True),
        (None, [b"b"], True),
    ],
)
def test_image_is_saved_if_all_attempts_differ(
    script: types.ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    old: bytes | None,
    takes: list[bytes],
    changed: bool,
) -> None:
    def take(name: str, theme: str, folder: Path) -> Path:
        image = folder / "image.png"
        image.write_bytes(takes.pop(0))
        return image

    def differs(image: Path, target: Path) -> bool:
        return not target.exists() or image.read_bytes() != target.read_bytes()

    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(script.tempfile, "tempdir", str(tmp_path / "tmp"))
    monkeypatch.setattr(script, "IMAGES", tmp_path)
    monkeypatch.setattr(script, "_take", take)
    monkeypatch.setattr(script, "_differs", differs)
    target = tmp_path / "ui.Part-light.png"
    if old:
        target.write_bytes(old)
    assert script.update("ui.Part", "light") is changed
    assert target.read_bytes() == (b"b" if changed else old)
    assert not takes
    assert not list((tmp_path / "tmp").iterdir())


def test_changes_and_errors_are_reported(
    script: types.ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def update(name: str, theme: str) -> bool:
        if theme == "dark":
            raise RuntimeError("no window")
        return name.endswith("Stc")

    names = ["ablib.ui.stc.Stc", "ablib.ui.stc.CalcDlg"]
    monkeypatch.setattr("sys.argv", ["screenshots.py", *names])
    monkeypatch.setattr(script.shutil, "which", lambda tool: tool)
    monkeypatch.setattr(script, "update", update)
    assert script.main() == 1
    out, err = capsys.readouterr()
    assert out.splitlines() == [
        "Changed: ablib.ui.stc.Stc-light.png",
        "1 of 4 images changed, 2 failed",
    ]
    assert "ablib.ui.stc.CalcDlg-dark.png: no window" in err
