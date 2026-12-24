"""Tests for :mod:`ablib.cfgtoml` and the package metadata in :mod:`ablib`."""

import importlib.metadata
import importlib.util
import os
import sys
import types
from pathlib import Path
from typing import Any, ClassVar, Never

import pytest

import ablib
from ablib import cfgtoml
from tests.conftest import RESOURCES_DIR

BASE = (RESOURCES_DIR / "cfgtoml_base.toml").resolve()
USER = (RESOURCES_DIR / "cfgtoml_user.toml").resolve()


class AppConfig(cfgtoml.Config):
    CONVERTERS: ClassVar[dict[str, Any]] = {
        "editor": lambda v: v.data or "nano",
        "work_dir": cfgtoml.expand_path,
        "server": {
            "port": lambda v: int(v.data),
            "timeout": lambda v: v.data or 30,
        },
    }


def test_base_only() -> None:
    cfg = AppConfig(base_files=[BASE])
    assert cfg.map["editor"] == "nano"
    assert cfg.map["work_dir"] == RESOURCES_DIR.resolve() / "work"
    assert cfg.map["server"] == {
        "host": "localhost",
        "port": 8080,
        "timeout": 30,
    }
    assert cfg.org_map["editor"] == ""


def test_lazy_load_by_each_property() -> None:
    assert AppConfig([BASE]).org_map["server"]["port"] == 8080
    assert AppConfig([BASE]).source_info["editor"] == BASE


def test_merge_and_overwrite() -> None:
    cfg = AppConfig(base_files=[BASE])
    cfg.load([USER, USER, ""])
    assert cfg.map["editor"] == "vim"
    assert cfg.map["server"]["host"] == "localhost"
    assert cfg.map["server"]["port"] == 9090
    assert cfg.map["colors"] == {"fg": "green"}


def test_no_overwrite_prefix() -> None:
    cfg = cfgtoml.Config([USER], overwrite_prefix="")
    assert cfg.map["!colors"] == {"fg": "green"}


def test_overwrite_nested_tables(tmp_path: Path) -> None:
    base = tmp_path / "base.toml"
    base.write_text("[a]\nx = 1\n[a.b]\ny = 1\n", encoding="utf-8")
    user = tmp_path / "user.toml"
    user.write_text('["!a"]\nz = 2\n["!a"."!b"]\ny = 2\n', encoding="utf-8")
    cfg = cfgtoml.Config([base, user])
    assert cfg.map == {"a": {"z": 2, "b": {"y": 2}}}
    assert cfg.source_info == {"a": {"z": user, "b": {"y": user}}}


def test_source_info() -> None:
    cfg = AppConfig(base_files=[BASE])
    cfg.load([USER])
    assert cfg.source_info["editor"] == USER
    assert cfg.source_info["server"] == {"host": BASE, "port": USER}
    assert cfg.source_info["colors"] == {"fg": USER}


def test_update() -> None:
    cfg = AppConfig(base_files=[BASE])
    cfg.load([USER], update=True)
    assert cfg.map["server"]["port"] == 9090
    cfg.load()
    result = cfg.load([], update=True)
    assert result is cfg.map
    cfg.load([USER], update=True)
    assert cfg.map["server"]["port"] == 9090
    cfg.load()
    assert cfg.map["server"]["port"] == 8080


def test_table_replaces_value(tmp_path: Path) -> None:
    path = tmp_path / "replace.toml"
    path.write_text('server = "none"\n[colors]\nfg = 1\n', encoding="utf-8")
    other = tmp_path / "other.toml"
    other.write_text('[server]\nport = "1"\n', encoding="utf-8")
    cfg = AppConfig([path, other])
    assert cfg.map["server"] == {"port": 1, "timeout": 30}
    cfg = AppConfig([path])
    with pytest.raises(cfgtoml.ConfigCustomizationError, match="'port' in"):
        cfg.load()


def test_converter_table_for_missing_values() -> None:
    cfg = cfgtoml.Config(converters={"server": {"port": lambda v: v}})
    assert cfg.map == {"server": {"port": (None, None)}}
    cfg = cfgtoml.Config([BASE], converters={"editor": {"x": lambda v: v}})
    assert cfg.map["editor"] == {"x": (None, None)}


def test_converter_error() -> None:
    # int rejects the host string, which the error names
    cfg = cfgtoml.Config([BASE], converters={"server": {"host": int}})  # ty: ignore[invalid-argument-type]
    with pytest.raises(cfgtoml.ConfigCustomizationError, match="'host'"):
        cfg.load()


def test_invalid_toml(tmp_path: Path) -> None:
    path = tmp_path / "invalid.toml"
    path.write_text("key = ", encoding="utf-8")
    with pytest.raises(cfgtoml.ConfigError, match="Invalid TOML"):
        cfgtoml.Config([path]).load()


def test_expand_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CFG_TEST_DIR", str(tmp_path))
    value = cfgtoml.ConfigValue
    assert cfgtoml.expand_path(value("", BASE)) is None
    assert cfgtoml.expand_path(value("$CFG_TEST_DIR/a", BASE)) == tmp_path / "a"
    assert cfgtoml.expand_path(value("rel", None)) == cfgtoml.Path("rel")
    assert cfgtoml.expand_path(value("rel", BASE)) == BASE.parent / "rel"


def test_template(tmp_path: Path) -> None:
    path = tmp_path / "cfgtoml" / "user.toml"
    cfgtoml.create_user_config_template(path, "Test Configuration")
    text = path.read_text(encoding="utf-8")
    assert "# Test Configuration" in text
    assert cfgtoml.Config([path]).load() == {}
    path.write_text("a = 1\n", encoding="utf-8")
    cfgtoml.create_user_config_template(path, "Other")
    assert path.read_text(encoding="utf-8") == "a = 1\n"


# ============================================================================ #
# Package metadata


def load_package_copy() -> types.ModuleType:
    """Execute ``ablib/__init__.py`` again as a separate module."""
    spec = importlib.util.spec_from_file_location("ablib_copy", ablib.__file__)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_package_info() -> None:
    assert ablib.PKG_INFO["name"] == "ablib"
    assert ablib.PKG_INFO["version"] == ablib.VERSION
    assert (ablib.PROJDIR / "pyproject.toml").is_file()


def test_frozen_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable = tmp_path / "app.exe"
    executable.write_bytes(b"")
    os.utime(executable, (0, 1000))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "9.8.7")
    module = load_package_copy()
    assert tmp_path == module.PROJDIR
    assert module.BUILD == "1000"
    assert module.VERSION == "9.8.7"


def test_missing_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pyproject.toml").write_text("invalid", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "missing.exe"))

    def not_found(name: str) -> Never:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", not_found)
    with pytest.raises(AttributeError, match="Version info is inaccessible"):
        load_package_copy()


def test_toml_with_other_encoding(tmp_path: Path) -> None:
    path = tmp_path / "ansi.toml"
    path.write_bytes('key = "ä"'.encode("cp1252"))
    with pytest.raises(cfgtoml.ConfigError, match="Invalid TOML"):
        cfgtoml.Config([path]).load()
