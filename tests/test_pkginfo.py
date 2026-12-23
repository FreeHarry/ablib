"""Tests for :mod:`ablib.pkginfo`."""

import copy
import datetime
import re
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ablib import pkginfo

# Possible version variants in correct sort order
VERSIONS = [
    "0",
    "0.9",
    "1.0.dev456",
    "1.0a1",
    "1.0a2.dev456",
    "1.0a2",
    "1.0a12",
    "1.0b1",
    "1.0b2.post345.dev456",
    "1.0b2.post345",
    "1.0rc1",
    "1.0",
    "1.0.post2.dev333",
    "1.0.post2",
    "1.1a1",
    "1.1.0.1",
    "2",
    "2012.1",
]


@pytest.fixture
def pkgdir(tmp_path: Path) -> Path:
    for subpath in ["a.txt", "b.dat", "sub/c.txt", "sub/deep/d.txt", "x.txt"]:
        path = tmp_path / "pkg" / subpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(subpath, encoding="utf-8")
    return tmp_path


def test_version_order() -> None:
    versions = [pkginfo.Version(v) for v in VERSIONS]
    assert versions == sorted(versions)
    assert pkginfo.Version("1.1.0.0a1") == pkginfo.Version("1.1a1")
    assert pkginfo.Version("1.0b2.post1").is_postrelease
    assert re.fullmatch(pkginfo.VERSION_PATTERN, "1.0rc1", re.VERBOSE | re.I)
    with pytest.raises(pkginfo.InvalidVersion):
        pkginfo.Version("one")


@given(st.dates())
def test_date(date: datetime.date) -> None:
    result = pkginfo.Date(date.isoformat())
    assert isinstance(result, datetime.date)
    assert result == date


def test_date_supports_the_methods_of_its_base() -> None:
    date = pkginfo.Date("2026-01-31")
    assert date + datetime.timedelta(days=1) == pkginfo.Date("2026-02-01")
    assert date.replace(day=1) == pkginfo.Date(2026, 1, 1)
    assert isinstance(pkginfo.Date.today(), pkginfo.Date)
    assert copy.copy(date) == date


@pytest.mark.parametrize(
    ("datestr", "error"),
    [("1970-01", TypeError), ("aaa", ValueError), ("1970-13-01", ValueError)],
)
def test_invalid_date(datestr: str, error: type[Exception]) -> None:
    with pytest.raises(error):
        pkginfo.Date(datestr)


def test_find_pkg_data_files(
    pkgdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(pkgdir)
    files = pkginfo.find_pkg_data_files(
        {
            "pkg": ["# comment", "", "include *.txt", "exclude x.txt"],
            ("pkg", "data"): ["recursive-include sub *.txt"],
        },
        subdir="default",
    )
    assert Path.cwd() == pkgdir
    assert files == [
        (Path("pkg/a.txt"), Path("default/a.txt")),
        (Path("pkg/sub/c.txt"), Path("data/sub/c.txt")),
        (Path("pkg/sub/deep/d.txt"), Path("data/sub/deep/d.txt")),
    ]
    files = pkginfo.find_pkg_data_files({"pkg": ["include a.txt"]})
    assert files == [(Path("pkg/a.txt"), Path("a.txt"))]


def test_find_pkg_data_files_restores_cwd(
    pkgdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(pkgdir)
    with pytest.raises(FileNotFoundError):
        pkginfo.find_pkg_data_files({"missing": ["include *"]})
    assert Path.cwd() == pkgdir


def test_find_pkg_data_files2(
    pkgdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(pkgdir)
    root = pkgdir / "pkg"
    files = pkginfo.find_pkg_data_files2(
        {"pkg": ["*.dat"], ("pkg", "data"): ["**/d.txt"]}
    )
    assert files == [
        (root / "b.dat", Path("b.dat")),
        (root / "sub" / "deep" / "d.txt", Path("data/sub/deep/d.txt")),
    ]
    files = pkginfo.find_pkg_data_files2({"pkg": ["a.*"]}, subdir="x")
    assert files == [(root / "a.txt", Path("x/a.txt"))]


def test_find_pkg_data_files2_skips_hidden_names(
    pkgdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(pkgdir)
    (pkgdir / "pkg" / ".hidden.dat").write_text("", encoding="utf-8")
    files = pkginfo.find_pkg_data_files2({"pkg": ["*.dat"]})
    assert [dst for _src, dst in files] == [Path("b.dat")]


def test_find_pkg_data_files2_takes_named_hidden_names(
    pkgdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(pkgdir)
    (pkgdir / "pkg" / ".hidden.dat").write_text("", encoding="utf-8")
    files = pkginfo.find_pkg_data_files2({("pkg", None): [".hidden.dat"]})
    assert files == [(pkgdir / "pkg" / ".hidden.dat", Path(".hidden.dat"))]
