"""Tests for :mod:`ablib.cadenv` with a fictional Tebis installation."""

import codecs
import os
import subprocess
import types
from pathlib import Path, PureWindowsPath
from typing import Any

import pytest

from ablib import cadenv

VERSION_INI = """\
[APPLICATION]
displayname = Tebis V4.1
name = tebis
previous = Tebis V4.0

[EXECUTABLES]
cnfbuilder = builder.exe
mainapp = tebis.exe
"""

CONFIG = """\
[General]
appdir = {root}/app
cnfbuilder = {root}/app/old_builder.exe
publicdir = $ABLIB_PUBLIC
userdir = {root}/user
tempdir =
cctdir = {root}/cct
workdir = work
unknown = x

[ReplaceTable]
home = ('^home=.*$', 'home={{workdir}}')

[CCT]
std = standard.cct
sep =
note = # comment

[CCT : Group A]
special = group.cct
workdir = groupwork
"""


def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding=encoding)
    return path


@pytest.fixture
def tebis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a fictional Tebis installation and configuration in tmp_path."""
    monkeypatch.setenv("ABLIB_PUBLIC", "/public")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    write(tmp_path / "app" / "version.ini", VERSION_INI)
    write(
        tmp_path / "cct" / "group.cct",
        # The path ends before the trailing blanks
        f"PATH/LIBRARIES : {tmp_path}/libs  \n"
        f" PATH/TEMPLATES : {tmp_path}/tpl\n",
    )
    write(tmp_path / "cct" / "standard.cct", "")
    write(
        tmp_path / "user" / "Tebis V4.0" / "config" / "tebis.cfg",
        "home=old\nother=1\n",
    )
    return write(tmp_path / "tebis.cfg", CONFIG.format(root=tmp_path))


class FakeProcess:
    pid = 99

    def __init__(
        self, log: list[object], command: list[str], **kwargs: object
    ) -> None:
        log.append((command, kwargs))
        self.log = log

    def wait(self) -> None:
        self.log.append("wait")


@pytest.fixture
def popen(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Fake Windows process start; return the log of commands and waits."""
    log = []
    startupinfo = types.SimpleNamespace(dwFlags=0, wShowWindow=1)
    monkeypatch.setattr(
        subprocess, "STARTUPINFO", lambda: startupinfo, raising=False
    )
    monkeypatch.setattr(subprocess, "STARTF_USESHOWWINDOW", 1, raising=False)
    monkeypatch.setattr(subprocess, "SW_HIDE", 0, raising=False)
    monkeypatch.setattr(
        subprocess, "Popen", lambda cmd, **kw: FakeProcess(log, cmd, **kw)
    )
    monkeypatch.setattr(os, "listdrives", lambda: [], raising=False)
    return log


# ============================================================================ #
# Helper functions


def test_detect_encoding(tmp_path: Path) -> None:
    bom = tmp_path / "bom.ini"
    bom.write_bytes(codecs.BOM_UTF8 + b"[a]")
    plain = write(tmp_path / "plain.ini", "[a]")
    assert cadenv.detect_encoding(bom) == "utf-8-sig"
    assert cadenv.detect_encoding(plain) == "cp1252"
    assert cadenv.detect_encoding(tmp_path / "missing") == "cp1252"


def test_read_tebis_version_ini(tmp_path: Path) -> None:
    write(tmp_path / "version.ini", VERSION_INI, "utf-8-sig")
    info = cadenv.read_tebis_version_ini(tmp_path)
    assert info["APPLICATION"]["displayname"] == "Tebis V4.1"


class WinPath(PureWindowsPath):
    r"""Windows path whose drive Z: is the share point \\srv\share."""

    def samefile(self, other: object) -> bool:
        if (str(self), str(other)) != ("Z:\\", "\\\\srv\\share"):
            raise OSError("other drive")
        return True


def test_make_drive_logical(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cadenv, "Path", WinPath)
    monkeypatch.setattr(
        os, "listdrives", lambda: ["C:\\", "Z:\\"], raising=False
    )
    assert str(cadenv.make_drive_logical("C:\\x")) == "C:\\x"
    assert str(cadenv.make_drive_logical("\\\\srv\\share\\x")) == "Z:\\x"
    surrogate = cadenv.make_drive_logical("\\\\other\\x\\y", "C:\\")
    assert str(surrogate) == "C:\\"
    assert cadenv.make_drive_logical("\\\\other\\x\\y") is None


# ============================================================================ #
# Configuration


def test_tebis_config_reads_sections(
    tebis: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    config = cadenv.TebisConfig(cadenv.TEBIS_DEFAULT_CONFIG)
    config.add("", str(tmp_path / "missing"), str(tebis))
    assert "Option 'unknown' is not valid" in caplog.text
    assert config.sections() == [
        "General",
        "ReplaceTable",
        "CCT",
        "CCT:Group A",
    ]
    assert config["General"]["publicdir"] == "/public"
    assert "unknown" not in config.options("General")
    ((regex, repl),) = config.values("ReplaceTable")
    assert regex.sub("x", "a\nhome=1\n") == "a\nx\n"
    assert repl == "home={workdir}"
    assert config.items("CCT") == [("std", "standard.cct"), ("sep", "")]
    assert len(config) == 4
    assert list(config) == config.sections()
    assert "  std                 : standard.cct" in str(config)
    assert repr(config) == str(config)


def test_tebis_config_clear_and_empty_add(tebis: Path) -> None:
    config = cadenv.TebisConfig()
    assert len(config) == 0
    config.add()
    config.set("CCT", "x", "y")
    config.clear()
    assert len(config) == 0


def test_tebis_config_rejects_multiple_colons() -> None:
    config = cadenv.TebisConfig()
    with pytest.raises(cadenv.ConfigError, match="Multiple colons"):
        config.set("CCT:a:b", "x", "y")


def test_tebis_env_config_and_cct_data(tebis: Path) -> None:
    env = cadenv.TebisEnv(str(tebis))
    config = env.get_config()
    assert env.get_config() is config
    assert env.get_cct_data() == [
        (None, "standard.cct"),
        (None, "---"),
        ("Group A", "group.cct"),
    ]
    tebis.write_text("[CCT]\nx = y.cct\n", encoding="utf-8")
    os.utime(tebis, (1, 1))
    assert env.get_cct_data() == [(None, "y.cct")]


def test_tebis_env_uses_cache(tebis: Path, tmp_path: Path) -> None:
    user = write(tmp_path / "user.cfg", "[CCT]\nown = own.cct\n")
    env = cadenv.TebisEnv(tebis, user, tmp_path / "cache")
    assert "own" in env.get_config().options("CCT")
    assert len(list((tmp_path / "cache").iterdir())) == 2
    env.reset_config()
    assert env.get_config().options("CCT") == ["std", "sep", "own"]


# ============================================================================ #
# Opening cad files


def test_popen_cad(
    tebis: Path,
    tmp_path: Path,
    popen: list[Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    env = cadenv.TebisEnv(str(tebis))
    pid = env.popen_cad(
        "part.tbs",
        "group.cct",
        cctgroup="Group A",
        workdir=str(tmp_path / "project"),
        wait=True,
        suppress_msg=True,
    )
    assert pid == 99
    assert (tmp_path / "libs").is_dir()
    assert (tmp_path / "tpl").is_dir()
    assert "automatically corrected" in caplog.text

    (builder, kwargs), wait1, (app, app_kwargs), wait2 = popen
    usercfg = tmp_path / "user" / "Tebis V4.1" / "config" / "tebis.cfg"
    assert builder == [
        str(tmp_path / "app" / "builder.exe"),
        "-cct",
        str(tmp_path / "cct" / "group.cct"),
        "-ccd",
        str(tmp_path / "app" / "version.ccd"),
        "-cfg",
        str(usercfg),
    ]
    assert kwargs["stdout"] == subprocess.DEVNULL
    assert kwargs["startupinfo"].dwFlags == 1
    assert (wait1, wait2) == ("wait", "wait")
    assert app == [str(tmp_path / "app" / "tebis.exe"), "part.tbs"]
    # Only paths on a drive are kept
    parent = "project" if tmp_path.drive else Path.home() / "Documents"
    workdir = str(tmp_path / parent / "groupwork")
    assert app_kwargs["env"]["tebis_src_workdir"] == workdir
    assert usercfg.read_text(encoding="cp1252") == f"home={workdir}\nother=1\n"


def test_popen_cad_with_cache_and_existing_user_dir(
    tebis: Path, tmp_path: Path, popen: list[Any]
) -> None:
    write(tmp_path / "user" / "Tebis V4.1" / "config" / "tebis.cfg", "x=1\n")
    env = cadenv.TebisEnv(str(tebis), cachedir=str(tmp_path / "cache"))
    assert env.popen_cad("part.tbs", "standard.cct") == 99
    assert popen[0][0][2].startswith(str(tmp_path / "cache"))
    assert len(popen) == 3
    assert "stdout" not in popen[2][1]


def test_popen_cad_without_cct_template(tebis: Path) -> None:
    env = cadenv.TebisEnv(str(tebis))
    with pytest.raises(OSError, match="CCT template"):
        env.popen_cad("part.tbs", "missing.cct")
    with pytest.raises(OSError, match="CCT template"):
        env.popen_cad("part.tbs", "")
    with pytest.raises(OSError, match="CCT template"):
        env.popen_cad("part.tbs", None)


def test_popen_cad_without_user_configuration(
    tebis: Path, tmp_path: Path, popen: list[Any]
) -> None:
    (tmp_path / "user" / "Tebis V4.0" / "config" / "tebis.cfg").unlink()
    (tmp_path / "user" / "Tebis V4.0" / "config").rmdir()
    (tmp_path / "user" / "Tebis V4.0").rmdir()
    env = cadenv.TebisEnv(str(tebis))
    with pytest.raises(FileNotFoundError, match=r"Tebis V4\.1"):
        env.popen_cad("part.tbs", "standard.cct")


def test_tebis_config_without_defaults_ignores_general() -> None:
    config = cadenv.TebisConfig()
    config.set("General", "x", "y")
    assert len(config) == 0
