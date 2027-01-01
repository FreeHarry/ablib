"""The screenshots of the documentation match the documented objects."""

import importlib.util
import pkgutil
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
