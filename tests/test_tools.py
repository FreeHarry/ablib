"""Tests for the CLI tools in :mod:`ablib.tools`, except the larger ones."""

import sys
from collections.abc import Callable
from importlib.machinery import ModuleSpec
from pathlib import Path

import pytest

from ablib.tools import builddist, buildimglib


@pytest.mark.parametrize(
    ("name", "launch"),
    [
        ("builddist", builddist.launch),
        ("buildimglib", buildimglib.launch),
    ],
)
def test_help_shows_the_command_name(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    launch: Callable[[], None],
) -> None:
    # Launchers on Windows run as zip file, which changes argparse's default
    spec = ModuleSpec("__main__", None)
    monkeypatch.setattr(sys.modules["__main__"], "__spec__", spec)
    monkeypatch.setattr(sys, "argv", [f"{name}.exe", "--help"])
    with pytest.raises(SystemExit, match="0"):
        launch()
    assert capsys.readouterr().out.startswith(f"usage: {name} ")


# ============================================================================ #
# buildimglib


def test_buildimglib_rejects_missing_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "missing.cfg"
    monkeypatch.setattr(sys, "argv", ["buildimglib", str(path)])
    with pytest.raises(SystemExit, match="2"):
        buildimglib.launch()
    assert "missing.cfg' doesn't exist!" in capsys.readouterr().err


def test_buildimglib(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = tmp_path / "images.cfg"
    config.touch()
    built = []
    monkeypatch.setattr(
        buildimglib.imgembed, "build_image_db_from_cfg", built.append
    )
    monkeypatch.setattr(sys, "argv", ["buildimglib"])
    with pytest.raises(SystemExit, match="2"):
        buildimglib.launch()
    assert "required: config" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["buildimglib", str(config)])
    buildimglib.launch()
    assert built == [str(config)]
