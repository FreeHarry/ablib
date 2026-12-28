"""Metadata has a single source: 'pyproject.toml'."""

import tomllib
from pathlib import Path

from ablib import PKG_INFO, VERSION

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def test_metadata_matches_pyproject() -> None:
    with PYPROJECT.open("rb") as f:
        project = tomllib.load(f)["project"]
    assert project["version"] == VERSION
    assert project["name"] == PKG_INFO["name"]


def test_pkg_info_is_complete() -> None:
    assert all(PKG_INFO[key] for key in ("name", "title", "version"))
