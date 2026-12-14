"""Tests for ``ablib.pkginfo``."""

import datetime
import os
import re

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
def pkgdir(tmp_path):
    for subpath in ["a.txt", "b.dat", "sub/c.txt", "sub/deep/d.txt", "x.txt"]:
        path = tmp_path / "pkg" / subpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(subpath, encoding="utf-8")
    return tmp_path


def test_version_order():
    versions = [pkginfo.Version(v) for v in VERSIONS]
    assert versions == sorted(versions)
    assert pkginfo.Version("1.1.0.0a1") == pkginfo.Version("1.1a1")
    assert pkginfo.Version("1.0b2.post1").is_postrelease
    assert re.fullmatch(pkginfo.VERSION_PATTERN, "1.0rc1", re.VERBOSE | re.I)
    with pytest.raises(pkginfo.InvalidVersion):
        pkginfo.Version("one")


@given(st.dates())
def test_date(date):
    result = pkginfo.Date(date.isoformat())
    assert isinstance(result, datetime.date)
    assert result == date


@pytest.mark.parametrize(
    ("datestr", "error"),
    [("1970-01", TypeError), ("aaa", ValueError), ("1970-13-01", ValueError)],
)
def test_invalid_date(datestr, error):
    with pytest.raises(error):
        pkginfo.Date(datestr)


def test_find_pkg_data_files(pkgdir, monkeypatch):
    monkeypatch.chdir(pkgdir)
    cwd = os.getcwd()
    files = pkginfo.find_pkg_data_files(
        {
            "pkg": ["# comment", "", "include *.txt", "exclude x.txt"],
            ("pkg", "data"): ["recursive-include sub *.txt"],
        },
        subdir="default",
    )
    assert os.getcwd() == cwd
    assert files == [
        (os.path.join("pkg", "a.txt"), os.path.join("default", "a.txt")),
        (
            os.path.join("pkg", "sub", "c.txt"),
            os.path.join("data", "sub", "c.txt"),
        ),
        (
            os.path.join("pkg", "sub", "deep", "d.txt"),
            os.path.join("data", "sub", "deep", "d.txt"),
        ),
    ]


def test_find_pkg_data_files_restores_cwd(pkgdir, monkeypatch):
    monkeypatch.chdir(pkgdir)
    with pytest.raises(FileNotFoundError):
        pkginfo.find_pkg_data_files({"missing": ["include *"]})
    assert os.getcwd() == str(pkgdir)


def test_find_pkg_data_files2(pkgdir, monkeypatch):
    monkeypatch.chdir(pkgdir)
    root = pkgdir / "pkg"
    files = pkginfo.find_pkg_data_files2(
        {"pkg": ["*.dat"], ("pkg", "data"): ["**/d.txt"]}
    )
    assert files == [
        (str(root / "b.dat"), "b.dat"),
        (
            str(root / "sub" / "deep" / "d.txt"),
            os.path.join("data", "sub", "deep", "d.txt"),
        ),
    ]
    files = pkginfo.find_pkg_data_files2({"pkg": ["a.*"]}, subdir="x")
    assert files == [(str(root / "a.txt"), os.path.join("x", "a.txt"))]
