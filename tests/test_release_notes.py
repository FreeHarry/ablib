"""Release notes are taken from the changelog."""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "dev/scripts/release_notes.py"
CHANGELOG = """\
# Changelog

## [Unreleased]

### Added
- Pending.

## [1.1.0] - 2020-02-02

### Fixed
- Second.

## [1.0.0] - 2020-01-01
First.
"""
FOOTER = "\n---\nFooter.\n"


def run(
    tmp_path: Path, version: str, text: str = CHANGELOG
) -> subprocess.CompletedProcess[str]:
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(text, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), version, str(changelog)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_prints_only_the_requested_section(tmp_path: Path) -> None:
    assert run(tmp_path, "1.1.0").stdout == "### Fixed\n- Second.\n"


@pytest.mark.parametrize("footer", ["", FOOTER])
def test_last_section_excludes_footer(tmp_path: Path, footer: str) -> None:
    result = run(tmp_path, "1.0.0", CHANGELOG + footer)
    assert result.stdout == "First.\n"


@pytest.mark.parametrize("version", ["1.2.0rc1", "1.2.0.dev1"])
def test_prerelease_prints_unreleased(tmp_path: Path, version: str) -> None:
    assert run(tmp_path, version).stdout == "### Added\n- Pending.\n"


def test_post_release_prints_its_own_section(tmp_path: Path) -> None:
    text = CHANGELOG.replace("1.1.0", "1.1.0.post1")
    assert run(tmp_path, "1.1.0.post1", text).stdout == "### Fixed\n- Second.\n"


def test_prerelease_without_unreleased_prints_nothing(tmp_path: Path) -> None:
    text = "# Changelog\n\n## [1.0.0] - 2020-01-01\nFirst.\n"
    result = run(tmp_path, "1.1.0rc1", text)
    assert result.returncode == 0
    assert not result.stdout.strip()


def test_default_is_the_changelog_of_the_project() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "2.2.2"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "Dependency `wheel`" in result.stdout


def test_unknown_version_returns_error(tmp_path: Path) -> None:
    result = run(tmp_path, "9.9.9")
    assert result.returncode == 1
    assert "9.9.9" in result.stderr
    assert not result.stdout
