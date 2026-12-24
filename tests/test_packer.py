"""Tests for :mod:`ablib.packer`."""

import errno
import os
import time
import zipfile
import zlib
from pathlib import Path
from typing import Never

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ablib import packer
from ablib.etc import ProcessBreakError


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "source.txt"
    path.write_bytes(b"fictional content\n" * 5000)
    return path


def test_zip_unzip_round_trip(tmp_path: Path, source: Path) -> None:
    archive = tmp_path / "archive.zip"
    zipped, unzipped = [], []
    with packer.ZipFile(archive, "w", 7) as fzip:
        assert fzip.zip(source, "member", zipped.append)
        assert fzip.zip(tmp_path, "folder/")
        fzip.set_archive_comment("Grüße")
    assert sum(zipped) == source.stat().st_size

    target = tmp_path / "out" / "sub" / "member"
    with packer.ZipFile(archive) as fzip:
        assert fzip.compression == zipfile.ZIP_DEFLATED
        assert fzip.get_archive_comment() == "Grüße"
        assert fzip.unzip("member", target, unzipped.append)
        assert fzip.unzip(fzip.getinfo("folder/"), tmp_path / "out" / "dir")
        assert fzip.unzip("folder/", tmp_path / "out" / "dir")
    assert target.read_bytes() == source.read_bytes()
    assert sum(unzipped) == source.stat().st_size
    assert (tmp_path / "out" / "dir").is_dir()


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.binary(), st.integers(0, 9))
def test_round_trip_of_any_data(
    tmp_path: Path, data: bytes, level: int
) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(data)
    archive = tmp_path / "data.zip"
    with packer.ZipFile(archive, "w", level) as fzip:
        assert fzip.zip(path, "data.bin")
    target = tmp_path / "data.out"
    with packer.ZipFile(archive) as fzip:
        assert fzip.unzip("data.bin", target)
    assert target.read_bytes() == data


@pytest.mark.parametrize("level", [-1, 10])
def test_invalid_compression_level(tmp_path: Path, level: int) -> None:
    with pytest.raises(ValueError, match="between 0-9"):
        packer.ZipFile(tmp_path / "a.zip", "w", level)


def test_compression_level_applies_to_its_archive_only(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text(" ".join(map(str, range(20000))), encoding="utf-8")
    default = zlib.Z_DEFAULT_COMPRESSION
    with (
        packer.ZipFile(tmp_path / "fast.zip", "w", 1) as fast,
        packer.ZipFile(tmp_path / "best.zip", "w", 9) as best,
    ):
        fast.zip(source, "m")
        best.zip(source, "m")
        sizes = [f.getinfo("m").compress_size for f in (best, fast)]
    assert sizes[0] != sizes[1]
    assert default == zlib.Z_DEFAULT_COMPRESSION


def test_zip_with_zipinfo_and_stored(tmp_path: Path, source: Path) -> None:
    archive = tmp_path / "archive.zip"
    with packer.ZipFile(archive, "w", 0) as fzip:
        zinfo = zipfile.ZipInfo("named.txt", (2020, 1, 2, 3, 4, 6))
        assert fzip.zip(source, zinfo, store_winnt_file_attrs=True)
    with packer.ZipFile(archive) as fzip:
        assert fzip.getinfo("named.txt").compress_type == zipfile.ZIP_STORED


def test_unzip_replaces_file_and_restores_date(
    tmp_path: Path, source: Path
) -> None:
    archive = tmp_path / "archive.zip"
    with packer.ZipFile(archive, "w") as fzip:
        fzip.zip(source, zipfile.ZipInfo("m.txt", (2020, 1, 2, 3, 4, 6)))
    target = tmp_path / "m.txt"
    target.write_text("old", encoding="utf-8")
    with packer.ZipFile(archive) as fzip:
        assert fzip.unzip("m.txt", target, restore_mdate=True)
    expected = time.mktime((2020, 1, 2, 3, 4, 6, -1, -1, -1))
    assert target.stat().st_mtime == expected
    assert target.read_bytes() == source.read_bytes()


def breaking_callback(size: int) -> Never:
    raise ProcessBreakError


def test_zip_break(tmp_path: Path, source: Path) -> None:
    with packer.ZipFile(tmp_path / "a.zip", "w") as fzip:
        assert fzip.zip(source, "member", breaking_callback) is None


def test_unzip_break_removes_partial_file(tmp_path: Path, source: Path) -> None:
    archive = tmp_path / "a.zip"
    with packer.ZipFile(archive, "w") as fzip:
        fzip.zip(source, "member")
    target = tmp_path / "member"
    with packer.ZipFile(archive) as fzip:
        assert fzip.unzip("member", target, breaking_callback) is None
    assert not target.exists()


def test_zip_invalid_file_time(
    tmp_path: Path, source: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def invalid(filename: object, arcname: object = None) -> Never:
        raise OSError(errno.EINVAL, "Invalid argument")

    monkeypatch.setattr(zipfile.ZipInfo, "from_file", invalid)
    with (
        packer.ZipFile(tmp_path / "a.zip", "w") as fzip,
        pytest.raises(OSError, match=r"probably file time") as excinfo,
    ):
        fzip.zip(source)
    assert excinfo.value.filename == source


def test_zip_missing_file(tmp_path: Path) -> None:
    with (
        packer.ZipFile(tmp_path / "a.zip", "w") as fzip,
        pytest.raises(FileNotFoundError),
    ):
        fzip.zip(tmp_path / "missing.txt")


def test_io_agent(tmp_path: Path) -> None:
    path = tmp_path / "agent.txt"
    sizes = []
    with packer.IOAgent(sizes.append, path, "w", encoding="utf-8") as agent:
        agent.write("ab\n")
        agent.write("")
        assert agent.writable()
    with packer.IOAgent(None, path, "r", encoding="utf-8") as agent:
        assert list(agent) == ["ab\n"]
        agent.seek(0)
        assert agent.read() == "ab\n"
    with packer.IOAgent(None, path, "a", encoding="utf-8") as agent:
        agent.write("c")
    assert sizes == [3]
    assert path.read_text(encoding="utf-8") == "ab\nc"


def test_is_winnt() -> None:
    assert (os.name == "nt") == packer.IS_WINNT


def test_io_agent_before_opening(tmp_path: Path) -> None:
    with pytest.raises(AttributeError, match="isn't open"):
        _ = packer.IOAgent(None, tmp_path / "file").name
