"""Tests for the CLI tools in :mod:`ablib.tools`; fakes external commands."""

import errno
import os
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable, Iterator, Sequence
from importlib.machinery import ModuleSpec
from pathlib import Path
from typing import Never

import pytest

import ablib
from ablib.tools import builddoc, buildimglib, buildpkg


class Runs(list[list[str]]):
    """Fake :func:`subprocess.run`: record commands, return fixed results."""

    def __init__(self) -> None:
        super().__init__()
        self.returncodes: list[int] = []
        self.action: (
            Callable[[Sequence[object], dict[str, object]], object] | None
        ) = None

    def __call__(
        self, command: Sequence[str | os.PathLike[str]], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        self.append([str(part) for part in command])
        if self.action:
            self.action(command, kwargs)
        code = self.returncodes.pop(0) if self.returncodes else 0
        return subprocess.CompletedProcess[str](command, code, stdout="out")


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch) -> Runs:
    fake = Runs()
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


def write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("name", "launch"),
    [
        ("builddoc", builddoc.launch),
        ("buildimglib", buildimglib.launch),
        ("buildpkg", buildpkg.launch),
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
# builddoc


MAKE_PY = """\
from pathlib import Path

sphinxopts = ["-q"]
translations = ["de"]
builders = ["html", "htmlhelp"]
hhc = "hhc.exe"


def log(*args):
    with Path("calls.txt").open("a", encoding="utf-8") as fobj:
        fobj.write(" ".join(map(str, args)) + "\\n")


preprocess = lambda *args: log("pre", *args)
postprocess = lambda *args: log("post", *args)
"""


@pytest.fixture
def make_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(builddoc, "SPHINXBUILD", Path("sphinx-build"))
    monkeypatch.setattr(builddoc, "SPHINXINTL", Path("sphinx-intl"))
    return write(tmp_path / "docs" / "make.py", MAKE_PY)


def test_load_config_adds_defaults(make_py: Path) -> None:
    config = builddoc.load_config(make_py)
    assert config.sourcedir == "source"
    assert config.builders == ["html", "htmlhelp"]


def test_load_config_rejects_other_files(tmp_path: Path) -> None:
    with pytest.raises(ImportError, match="Can't load"):
        builddoc.load_config(write(tmp_path / "make.txt"))


def test_default_sphinx_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(builddoc, "IS_WINNT", False)
    path = builddoc.get_default_sphinx_env()["PATH"]
    assert path.startswith(str(Path(sys.exec_prefix, "bin")) + os.pathsep)
    monkeypatch.setattr(builddoc, "IS_WINNT", True)
    path = builddoc.get_default_sphinx_env()["PATH"]
    assert path.startswith(str(Path(sys.exec_prefix, "Scripts")))


def test_full_builddir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(builddoc, "BUILDDIR", Path("b"), raising=False)
    assert builddoc.get_full_builddir("html") == Path("b", "html")
    assert builddoc.get_full_builddir("html", "en") == Path("b", "html")
    assert builddoc.get_full_builddir("html", "de") == Path("b", "html-de")


def test_build_rejects_invalid_make_py(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"valid make\.py"):
        builddoc.build(write(tmp_path / "other.py"))


def test_build_make_mode(make_py: Path, runs: Runs) -> None:
    cwd = Path.cwd()
    builddoc.build(make_py)
    builddoc.build(make_py, "-a")
    builddoc.build(make_py, "gettext", "-E")
    assert runs == [
        ["sphinx-build", "-M", "help", "source", "build", "-q"],
        ["sphinx-build", "-q", "-a"],
        ["sphinx-build", "-M", "gettext", "source", "build", "-q", "-E"],
        ["sphinx-intl", "update", "-p", str(Path("build/gettext")), "-l", "de"],
    ]
    assert Path.cwd() == cwd


def test_build_auto(
    make_py: Path,
    runs: Runs,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(builddoc, "IS_WINNT", True)
    runs.returncodes = [0, 0, 0, 0, 0, 1]
    docs = make_py.parent
    write(docs / "build" / "htmlhelp" / "a.hhp")
    write(docs / "build" / "htmlhelp-de" / "a.hhp")
    builddoc.build(make_py, "auto")
    assert [cmd[:3] for cmd in runs] == [
        ["sphinx-build", "-b", "html"],
        ["sphinx-build", "-b", "htmlhelp"],
        ["hhc.exe", str(Path("build/htmlhelp/a.hhp"))],
        ["sphinx-build", "-b", "html"],
        ["sphinx-build", "-b", "htmlhelp"],
        ["hhc.exe", str(Path("build/htmlhelp-de/a.hhp"))],
    ]
    assert runs[3][-3:] == ["-q", "source", str(Path("build/html-de"))]
    output = capsys.readouterr().out
    assert "Error: out" in output
    assert "build succeeded." in output
    calls = (docs / "calls.txt").read_text(encoding="utf-8").splitlines()
    assert calls[0] == f"pre en html {Path('build/html')}"
    assert calls[-1] == f"post de htmlhelp {Path('build/htmlhelp-de')}"
    assert len(calls) == 8


def test_build_auto_without_hhp(
    make_py: Path,
    runs: Runs,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(builddoc, "IS_WINNT", True)
    builddoc.build(make_py, "auto")
    assert {cmd[0] for cmd in runs} == {"sphinx-build"}
    assert "No hhp-file found" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("text", "options"),
    [("", []), ('sphinxopts = "-q -j 2"', ["-q", "-j", "2"])],
)
def test_build_with_options_as_text(
    make_py: Path, runs: Runs, text: str, options: list[str]
) -> None:
    write(make_py, text)
    builddoc.build(make_py, "html")
    assert runs[0][5:] == options


def test_build_keeps_the_order_of_options(make_py: Path, runs: Runs) -> None:
    builddoc.build(make_py, "-b", "html", "source", "out")
    assert runs == [["sphinx-build", "-q", "-b", "html", "source", "out"]]


@pytest.mark.parametrize(
    ("builder", "returncodes"),
    [("html", [2]), ("gettext", [2]), ("gettext", [0, 2]), ("auto", [0, 2])],
)
def test_failed_build_stops(
    make_py: Path, runs: Runs, builder: str, returncodes: list[int]
) -> None:
    cwd = Path.cwd()
    count = len(returncodes)
    runs.returncodes = returncodes
    with pytest.raises(subprocess.CalledProcessError):
        builddoc.build(make_py, builder)
    assert len(runs) == count
    assert Path.cwd() == cwd


def test_builddoc_launch_reports_failed_build(
    make_py: Path,
    runs: Runs,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs.returncodes = [2]
    monkeypatch.setattr(sys, "argv", ["builddoc", str(make_py), "html"])
    with pytest.raises(SystemExit, match="1"):
        builddoc.launch()
    assert capsys.readouterr().err == "Error: sphinx-build failed (2).\n"


def test_builddoc_launch_reports_failed_shell_command(
    make_py: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def build(make_py: str, *args: str) -> Never:
        raise subprocess.CalledProcessError(3, "make images")

    monkeypatch.setattr(builddoc, "build", build)
    monkeypatch.setattr(sys, "argv", ["builddoc", str(make_py), "auto"])
    with pytest.raises(SystemExit, match="1"):
        builddoc.launch()
    assert capsys.readouterr().err == "Error: make images failed (3).\n"


def test_builddoc_launch_rejects_invalid_make_py(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "make.py"
    monkeypatch.setattr(sys, "argv", ["builddoc", str(path), "html"])
    with pytest.raises(SystemExit, match="2"):
        builddoc.launch()
    assert "error: The first argument must be" in capsys.readouterr().err


def test_builddoc_launch(
    make_py: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(make_py.parent)
    built = []
    monkeypatch.setattr(builddoc, "build", lambda *args: built.append(args))
    monkeypatch.setattr(sys, "argv", ["builddoc"])
    with pytest.raises(SystemExit, match="2"):
        builddoc.launch()
    assert "required: make_py" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["builddoc", "make.py", "html"])
    builddoc.launch()
    assert built == [("make.py", "html")]


@pytest.mark.parametrize(
    "options", [["--help"], ["html", "-a", "-E"], ["-b", "html", "src", "out"]]
)
def test_builddoc_launch_passes_options_to_sphinx(
    make_py: Path, monkeypatch: pytest.MonkeyPatch, options: list[str]
) -> None:
    monkeypatch.chdir(make_py.parent)
    built = []
    monkeypatch.setattr(builddoc, "build", lambda *args: built.append(args))
    monkeypatch.setattr(sys, "argv", ["builddoc", "make.py", *options])
    builddoc.launch()
    assert built == [("make.py", *options)]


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
    config = str(write(tmp_path / "images.cfg"))
    built = []
    monkeypatch.setattr(
        buildimglib.imgembed, "build_image_db_from_cfg", built.append
    )
    monkeypatch.setattr(sys, "argv", ["buildimglib"])
    with pytest.raises(SystemExit, match="2"):
        buildimglib.launch()
    assert "required: config" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["buildimglib", config])
    buildimglib.launch()
    assert built == [config]


# ============================================================================ #
# buildpkg


PYPROJECT = """\
[project]
name = "demo"
version = "1.0"
dependencies = ["ablib"]
"""

ISS = """\
#define MyAppName "Demo"
#define MyAppVersion "0.0"
#define MyAppSourceDir "x"
#define MyAppInstallerMarker ""
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Create a fictional project; record the documentation builds."""
    root = tmp_path / "demo"
    write(root / "pyproject.toml", PYPROJECT)
    write(root / "docs" / "make.py", 'builddir = "out"\n')
    write(root / "docs" / "out" / "html" / "index.html", "<html>")
    write(root / "src" / "demo.egg-info" / "PKG-INFO")
    write(root / "setup.iss", ISS)
    other = tmp_path / "ablib"
    write(other / "pyproject.toml", PYPROJECT.replace("demo", "ablib"))
    monkeypatch.setattr(ablib, "PROJDIR", other)
    buildpkg.read_pyproject_toml.cache_clear()
    buildpkg.read_doc_config.cache_clear()
    yield root
    buildpkg.read_pyproject_toml.cache_clear()
    buildpkg.read_doc_config.cache_clear()


def write_options(project: Path, options: str) -> None:
    """Add the options for buildpkg to the project's pyproject.toml."""
    text = f"{PYPROJECT}\n[tool.ablib.buildpkg]\n{options}\n"
    write(project / "pyproject.toml", text)


@pytest.fixture
def doc_builds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the documentation builds instead of running Sphinx."""
    builds = []
    monkeypatch.setattr(
        buildpkg.builddoc, "build", lambda *args: builds.append(args[1])
    )
    return builds


def test_read_pyproject_toml(project: Path) -> None:
    assert buildpkg.read_pyproject_toml(project)["project"]["name"] == "demo"


def test_find_project_path(project: Path) -> None:
    subdir = project / "src" / "demo"
    subdir.mkdir()
    assert buildpkg.find_project_path(project) == project.resolve()
    assert buildpkg.find_project_path(subdir) == project.resolve()
    write(subdir / "pyproject.toml")
    assert buildpkg.find_project_path(subdir) == subdir.resolve()


def test_read_options_defaults(project: Path) -> None:
    assert buildpkg.read_options(project) == buildpkg.DEFAULT_OPTIONS


@pytest.mark.parametrize(
    ("option", "error"),
    [
        ("doc = false", ValueError),
        ('docs = "no"', TypeError),
        ("output-path = 1", TypeError),
    ],
)
def test_read_options_rejects_invalid_options(
    project: Path, option: str, error: type[Exception]
) -> None:
    write_options(project, option)
    with pytest.raises(error, match=option.split(" ")[0]):
        buildpkg.read_options(project)


def test_print_cp_op(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    buildpkg.print_cp_op(tmp_path / "a", tmp_path / "b", tmp_path)
    buildpkg.print_cp_op(Path("/x"), Path("/y"), tmp_path)
    outside = f"{Path('/x')} => {Path('/y')}"
    assert capsys.readouterr().out == f"a => b\n{outside}\n"


def test_copy_move_and_remove_paths(tmp_path: Path) -> None:
    src = write(tmp_path / "src" / "file", "1")
    buildpkg.copy_path(src, tmp_path / "copy")
    buildpkg.copy_path(src.parent, tmp_path / "dircopy")
    write(tmp_path / "dircopy" / "old")
    buildpkg.copy_path(src.parent, tmp_path / "dircopy", clean=True)
    assert sorted(p.name for p in (tmp_path / "dircopy").iterdir()) == ["file"]
    buildpkg.move_path(tmp_path / "copy", tmp_path / "moved", clean=True)
    buildpkg.move_path(tmp_path / "dircopy", tmp_path / "dirmoved")
    assert (tmp_path / "moved").read_text(encoding="utf-8") == "1"
    assert (tmp_path / "dirmoved" / "file").exists()
    assert not (tmp_path / "dircopy").exists()
    buildpkg.remove_path(tmp_path / "moved", tmp_path / "src", tmp_path / "x")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dirmoved"]


def test_remove_path_keeps_the_target_of_a_link(tmp_path: Path) -> None:
    target = write(tmp_path / "target" / "file")
    link = tmp_path / "link"
    try:
        link.symlink_to(target.parent, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks need a privilege on Windows")
    buildpkg.remove_path(link)
    assert not link.is_symlink()
    assert target.exists()


def refuse_unlink(monkeypatch: pytest.MonkeyPatch, times: int) -> None:
    """Let the first calls of :func:`os.unlink` fail."""
    unlink = os.unlink
    errors = [PermissionError(errno.EACCES, "in use")] * times

    def fake(path: str, *, dir_fd: int | None = None) -> None:
        if errors:
            raise errors.pop()
        if dir_fd is None:
            unlink(path)
        else:
            unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", fake)


def test_remove_path_reports_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write(tmp_path / "dir" / "file")
    refuse_unlink(monkeypatch, times=2)
    with pytest.raises(PermissionError, match="in use"):
        buildpkg.remove_path(path.parent)
    assert path.exists()


def test_remove_path_removes_read_only_files_on_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write(tmp_path / "dir" / "file")
    monkeypatch.setattr(buildpkg, "IS_WINNT", True)
    refuse_unlink(monkeypatch, times=1)
    buildpkg.remove_path(path.parent)
    assert not path.parent.exists()


def test_perform_dist_keeps_the_build_error_if_cleaning_fails(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    refuse_unlink(monkeypatch, times=2)
    with pytest.raises(RuntimeError, match="stop"):
        fail_in_dist(project, [])
    assert "in use" in capsys.readouterr().err


def test_zip_dir(tmp_path: Path) -> None:
    write(tmp_path / "dir" / "file", "1")
    buildpkg.zip_dir(tmp_path / "a.zip", tmp_path / "dir")
    assert zipfile.ZipFile(tmp_path / "a.zip").namelist() == ["file"]
    assert (tmp_path / "dir").exists()
    buildpkg.zip_dir(tmp_path / "b.zip", tmp_path / "dir", clean=True)
    assert not (tmp_path / "dir").exists()


def fail_in_dist(project: Path, cwds: list[Path]) -> Never:
    with buildpkg.perform_dist(project):
        cwds.append(Path.cwd())
        write(project / "build" / "x")
        write(project / "dist" / "y")
        raise RuntimeError("stop")


def test_perform_dist_restores_cwd_and_cleans(project: Path) -> None:
    cwd, cwds = Path.cwd(), []
    with pytest.raises(RuntimeError, match="stop"):
        fail_in_dist(project, cwds)
    assert cwds == [project]
    assert Path.cwd() == cwd
    assert not (project / "build").exists()
    assert not (project / "dist").exists()


def test_create_iss_duplicate(project: Path) -> None:
    duplicate = buildpkg.create_iss_duplicate(project, project / "setup.iss")
    assert duplicate.read_text(encoding="utf-8-sig").splitlines() == [
        '#define MyAppName "Demo"',
        '#define MyAppVersion "1.0"',
        f'#define MyAppSourceDir "{project / "build"}"',
        f'#define MyAppInstallerMarker "{buildpkg.INSTALLER_MARKER}"',
    ]
    assert duplicate.parent == project


def test_create_iss_duplicate_leaves_no_file_on_error(project: Path) -> None:
    iss_file = project / "setup.iss"
    iss_file.write_bytes("; ä".encode("cp1252"))
    before = sorted(project.iterdir())
    with pytest.raises(UnicodeDecodeError):
        buildpkg.create_iss_duplicate(project, iss_file)
    assert sorted(project.iterdir()) == before


def test_build_source_pkg(
    project: Path,
    runs: Runs,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    buildpkg.build_source_pkg(project, tmp_path / "out")
    assert runs == [
        [sys.executable, "-m", "build", "-o", str(tmp_path / "out")]
    ]
    assert not (project / "src" / "demo.egg-info").exists()
    buildpkg.build_source_pkg(tmp_path, tmp_path / "out")
    assert "No 'pyproject.toml' found!" in capsys.readouterr().out
    assert len(runs) == 1


@pytest.mark.parametrize(
    ("sdist", "wheel", "flags"),
    [
        (True, False, [["--sdist"]]),
        (False, True, [["--wheel"]]),
        (False, False, []),
    ],
)
def test_build_source_pkg_with_selected_outputs(
    project: Path, runs: Runs, sdist: bool, wheel: bool, flags: list[list[str]]
) -> None:
    buildpkg.build_source_pkg(project, project / "out", sdist, wheel)
    assert [cmd[5:] for cmd in runs] == flags


def test_build_winnt_pkg_only_on_windows(
    project: Path,
    runs: Runs,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(buildpkg, "IS_WINNT", False)
    buildpkg.build_winnt_pkg(project, tmp_path / "out")
    assert runs == []
    assert capsys.readouterr().out == ""


def test_build_winnt_pkg(
    project: Path,
    runs: Runs,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(buildpkg, "IS_WINNT", True)
    output = tmp_path / "out" / "demo-1.0"
    buildpkg.build_winnt_pkg(project, output)
    assert "No 'setup_nt.py' found!" in capsys.readouterr().out

    write(project / "setup_nt.py")

    def cx_freeze(command: Sequence[object], kwargs: dict[str, object]) -> None:
        assert "env" not in kwargs
        write(project / "build" / "app.exe")
        write(project / f"build{buildpkg.INSTALLER_MARKER}" / "setup.exe")

    runs.action = cx_freeze
    buildpkg.build_winnt_pkg(project, output, zip=True)
    assert runs == [[sys.executable, str(project / "setup_nt.py"), "build"]]
    assert sorted(p.name for p in output.iterdir()) == [
        "demo-1.0-winnt.zip",
        "setup.exe",
        "winnt",
    ]
    assert (output / "winnt" / "app.exe").exists()
    assert not (output / "metadata").exists()


def test_build_winnt_pkg_without_installer(
    project: Path, runs: Runs, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(buildpkg, "IS_WINNT", True)
    write(project / "setup_nt.py")
    runs.action = lambda command, kwargs: write(project / "build" / "app.exe")
    buildpkg.build_winnt_pkg(project, tmp_path / "out")
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["winnt"]


@pytest.fixture
def winnt_runs(
    project: Path, runs: Runs, monkeypatch: pytest.MonkeyPatch
) -> Runs:
    """Fake cx_Freeze and Inno Setup for the project on Windows."""
    monkeypatch.setattr(buildpkg, "IS_WINNT", True)
    monkeypatch.setattr(shutil, "which", lambda name: name)
    write(project / "setup_nt.py")

    def action(command: Sequence[object], kwargs: dict[str, object]) -> None:
        build_dir = project / "build"
        if command[0] == buildpkg.INNO_SETUP_EXE:
            names = sorted(p.name for p in build_dir.iterdir())
            installer = f"build{buildpkg.INSTALLER_MARKER}/setup.exe"
            write(project / installer, " ".join(names))
        elif "build" in command[1:] and "-m" not in command:
            write(build_dir / "app.exe")

    runs.action = action
    return runs


def test_build_winnt_pkg_builds_installer(
    project: Path, winnt_runs: Runs, tmp_path: Path
) -> None:
    write(project / f"build{buildpkg.INSTALLER_MARKER}" / "old.exe")
    buildpkg.build_winnt_pkg(project, tmp_path / "out")
    assert [cmd[0] for cmd in winnt_runs] == [
        sys.executable,
        buildpkg.INNO_SETUP_EXE,
    ]
    assert not Path(winnt_runs[1][1]).exists()  # the duplicated iss-file
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "setup.exe",
        "winnt",
    ]


def test_messages_are_flushed_before_each_command(
    project: Path,
    winnt_runs: Runs,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = []
    fake = winnt_runs.action
    assert fake

    def action(command: Sequence[object], kwargs: dict[str, object]) -> None:
        events.append("run")
        fake(command, kwargs)

    winnt_runs.action = action
    monkeypatch.setattr(sys.stdout, "flush", lambda: events.append("flush"))
    buildpkg.build_winnt_pkg(project, tmp_path / "out")
    assert events == ["flush", "run"] * 2


def test_build_winnt_pkg_adds_docs_before_the_installer(
    project: Path, winnt_runs: Runs, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    buildpkg.build_winnt_pkg(project, out, winnt_docs=True)
    assert (out / "winnt" / "docs" / "index.html").exists()
    text = (out / "setup.exe").read_text(encoding="utf-8")
    assert text == "app.exe docs"


def test_build_winnt_pkg_needs_docs_for_winnt_docs(
    project: Path, winnt_runs: Runs, tmp_path: Path
) -> None:
    (project / "docs" / "make.py").unlink()
    with pytest.raises(FileNotFoundError, match="app's docs"):
        buildpkg.build_winnt_pkg(project, tmp_path / "out", winnt_docs=True)
    assert winnt_runs == []


@pytest.mark.parametrize(
    ("winnt", "installer", "names"),
    [
        (True, False, ["winnt"]),
        (False, True, ["setup.exe"]),
    ],
)
def test_build_winnt_pkg_with_selected_outputs(
    project: Path,
    winnt_runs: Runs,
    tmp_path: Path,
    winnt: bool,
    installer: bool,
    names: list[str],
) -> None:
    out = tmp_path / "out"
    buildpkg.build_winnt_pkg(project, out, winnt=winnt, installer=installer)
    assert [p.name for p in out.iterdir()] == names
    assert not (project / "build").exists()


def test_build_winnt_pkg_without_outputs(
    project: Path, winnt_runs: Runs, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    buildpkg.build_winnt_pkg(project, out, winnt=False, installer=False)
    assert winnt_runs == []


def test_build_installer_without_requirements(
    project: Path,
    runs: Runs,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    buildpkg.build_installer(project)
    assert "Inno Setup is not on $PATH" in capsys.readouterr().out
    (project / "setup.iss").unlink()
    buildpkg.build_installer(project)
    assert "No 'setup.iss' found!" in capsys.readouterr().out
    assert runs == []


def test_build_and_clean_doc(
    project: Path,
    doc_builds: list[str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    buildpkg.build_doc(project, fresh=True)
    buildpkg.build_doc(project)
    buildpkg.clean_doc(project)
    assert doc_builds == ["clean", "auto", "auto", "clean"]
    buildpkg.build_doc(tmp_path)
    buildpkg.clean_doc(tmp_path)
    buildpkg.copy_doc(tmp_path, tmp_path / "x")
    message = f"No '{buildpkg.DOCS_MAKE_PY}' found!"
    assert capsys.readouterr().out.count(message) == 3


def test_copy_doc(project: Path, tmp_path: Path) -> None:
    out = tmp_path / "dist" / "demo-1.0"
    buildpkg.copy_doc(project, out / "docs", zip=True)
    assert (out / "docs" / "index.html").exists()
    assert (out / "demo-1.0-docs.zip").exists()
    write(project / "docs" / "out" / "htmlhelp" / "a.chm")
    buildpkg.copy_doc(project, tmp_path / "many")
    assert sorted(p.name for p in (tmp_path / "many").iterdir()) == [
        "html",
        "htmlhelp",
    ]


def test_copy_doc_without_documentation(project: Path, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="pdf"):
        buildpkg.copy_doc(project, tmp_path / "x", "pdf")


def test_build(project: Path, doc_builds: list[str], runs: Runs) -> None:
    buildpkg.build(project, project)
    versioned = project / "dist-pkg" / "demo-1.0"
    assert (versioned / "docs" / "index.html").exists()
    assert (versioned / "demo-1.0-docs.zip").exists()
    assert doc_builds == ["clean", "auto", "clean"]
    assert [cmd[-1] for cmd in runs] == [str(versioned)] * 2


def test_build_cleans_zipped_dirs(
    project: Path,
    doc_builds: list[str],
    runs: Runs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(buildpkg, "IS_WINNT", True)
    write(project / "setup_nt.py")
    runs.action = lambda command, kwargs: write(project / "build" / "app.exe")
    buildpkg.build(project, clean_zipped_dirs=True)
    versioned = project / "dist-pkg" / "demo-1.0"
    assert sorted(p.name for p in versioned.iterdir()) == [
        "demo-1.0-docs.zip",
        "demo-1.0-winnt.zip",
    ]


def test_build_takes_options_from_pyproject(
    project: Path, doc_builds: list[str], runs: Runs
) -> None:
    write_options(project, 'output-path = "pkgs"\nclean-zipped-dirs = true')
    buildpkg.build(project)
    versioned = project / "pkgs" / "demo-1.0"
    assert [p.name for p in versioned.iterdir()] == ["demo-1.0-docs.zip"]
    assert not (project / buildpkg.OUTPUT_PATH).exists()


def test_build_arguments_override_pyproject(
    project: Path, doc_builds: list[str], runs: Runs
) -> None:
    write_options(
        project, 'output-path = "x"\ndocs = false\nclean-zipped-dirs = true'
    )
    buildpkg.build(project, "pkgs", docs=True, clean_zipped_dirs=False)
    assert (project / "pkgs" / "demo-1.0" / "docs" / "index.html").exists()
    assert not (project / "x").exists()


def test_build_without_docs(
    project: Path, doc_builds: list[str], runs: Runs
) -> None:
    buildpkg.build(project, docs=False)
    versioned = project / "dist-pkg" / "demo-1.0"
    assert doc_builds == []
    assert not (versioned / "docs").exists()
    assert not (versioned / "demo-1.0-docs.zip").exists()
    assert (project / "docs" / "out" / "html" / "index.html").exists()
    assert len(runs) == 2


def test_build_winnt_docs_without_separate_docs(
    project: Path, doc_builds: list[str], winnt_runs: Runs
) -> None:
    write_options(project, "winnt-docs = true\nsdist = false\nwheel = false")
    buildpkg.build(project, docs=False)
    versioned = project / "dist-pkg" / "demo-1.0"
    assert sorted(p.name for p in versioned.iterdir()) == [
        "demo-1.0-winnt.zip",
        "setup.exe",
        "winnt",
    ]
    assert (versioned / "winnt" / "docs" / "index.html").exists()
    assert doc_builds == ["clean", "auto", "clean"]


def test_build_checks_winnt_docs_before_building(
    project: Path, doc_builds: list[str], winnt_runs: Runs
) -> None:
    old = write(project / "dist-pkg" / "demo-1.0" / "old.whl")
    (project / "docs" / "make.py").unlink()
    with pytest.raises(FileNotFoundError, match="app's docs"):
        buildpkg.build(project, winnt_docs=True)
    assert old.exists()
    assert doc_builds == winnt_runs == []


def test_build_ignores_winnt_docs_without_app(
    project: Path, doc_builds: list[str], winnt_runs: Runs
) -> None:
    buildpkg.build(
        project, docs=False, winnt=False, installer=False, winnt_docs=True
    )
    assert doc_builds == []


@pytest.mark.parametrize(
    ("dependencies", "count"),
    [
        ('dependencies = ["ablib[gui]>=1.2"]', 2),
        ('dependencies = ["ABlib"]', 2),
        ('dependencies = ["ablib-extra"]', 1),
        ("", 1),
    ],
)
def test_build_adds_ablib_only_if_required(
    project: Path,
    doc_builds: list[str],
    runs: Runs,
    dependencies: str,
    count: int,
) -> None:
    text = PYPROJECT.replace('dependencies = ["ablib"]', dependencies)
    write(project / "pyproject.toml", text)
    buildpkg.build(project)
    assert len(runs) == count


@pytest.mark.parametrize(
    "output",
    [
        "build",
        "dist",
        "dist/sub",
        "docs",
        buildpkg.INSTALLER_DIR,
        "../ablib/dist",
    ],
)
def test_build_rejects_output_in_deleted_dirs(
    project: Path, doc_builds: list[str], runs: Runs, output: str
) -> None:
    package = write(project / output / "demo-1.0" / "old.whl")
    with pytest.raises(ValueError, match="must not be in"):
        buildpkg.build(project, output)
    assert package.exists()
    assert doc_builds == runs == []


@pytest.mark.parametrize(
    "builddir", ["../pkgs", "../pkgs/demo-1.0", "../pkgs/demo-1.0/docs"]
)
def test_build_rejects_output_overlapping_the_docs_builddir(
    project: Path, doc_builds: list[str], runs: Runs, builddir: str
) -> None:
    write(project / "docs" / "make.py", f"builddir = {builddir!r}\n")
    package = write(project / "pkgs" / "demo-1.0" / "old.whl")
    with pytest.raises(ValueError, match="must not contain each other"):
        buildpkg.build(project, "pkgs")
    assert package.exists()
    assert doc_builds == runs == []


def test_build_ignores_the_docs_builddir_without_docs(
    project: Path, doc_builds: list[str], runs: Runs
) -> None:
    write(project / "docs" / "make.py", 'builddir = "../pkgs"\n')
    buildpkg.build(project, "pkgs", docs=False)
    assert doc_builds == []
    assert len(runs) == 2


@pytest.mark.parametrize("name", ["build", "dist", buildpkg.INSTALLER_DIR])
def test_build_rejects_winnt_docs_from_deleted_dirs(
    project: Path, doc_builds: list[str], winnt_runs: Runs, name: str
) -> None:
    write(project / "docs" / "make.py", f'builddir = "../{name}/docs"\n')
    with pytest.raises(ValueError, match=r"builddir .* must not be in"):
        buildpkg.build(project, winnt_docs=True)
    assert doc_builds == winnt_runs == []


def test_build_allows_output_in_dist_of_unused_ablib(
    project: Path, doc_builds: list[str], runs: Runs
) -> None:
    text = PYPROJECT.replace('dependencies = ["ablib"]', "")
    write(project / "pyproject.toml", text)
    buildpkg.build(project, "../ablib/dist")
    versioned = project.parent / "ablib" / "dist" / "demo-1.0"
    assert (versioned / "docs" / "index.html").exists()


@pytest.mark.parametrize("subdir", ["", "sub"])
def test_build_rejects_output_containing_the_project(
    project: Path,
    doc_builds: list[str],
    runs: Runs,
    tmp_path: Path,
    subdir: str,
) -> None:
    root = tmp_path / "demo-1.0" / subdir
    shutil.copytree(project, root)
    with pytest.raises(ValueError, match="contains the sources"):
        buildpkg.build(root, tmp_path, clean_zipped_dirs=True)
    assert (root / "docs" / "make.py").exists()
    assert doc_builds == runs == []


@pytest.mark.parametrize("marker", ["pyproject.toml", ".git"])
def test_build_keeps_other_source_directories(
    project: Path,
    doc_builds: list[str],
    runs: Runs,
    tmp_path: Path,
    marker: str,
) -> None:
    source = write(tmp_path / "demo-1.0" / marker)
    with pytest.raises(ValueError, match="source directory"):
        buildpkg.build(project, tmp_path)
    assert source.exists()
    assert doc_builds == runs == []


def test_build_replaces_earlier_output(
    project: Path, doc_builds: list[str], runs: Runs
) -> None:
    old = write(project / "dist-pkg" / "demo-1.0" / "old.whl")
    other = write(project / "dist-pkg" / "demo-0.9" / "old.whl")
    buildpkg.build(project)
    assert not old.exists()
    assert other.exists()


def test_build_without_project(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="doesn't exist"):
        buildpkg.build(tmp_path / "missing")


def test_buildpkg_launch_without_project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(buildpkg, "PYPROJECT_TOML", Path("fictional.toml"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["buildpkg"])
    with pytest.raises(SystemExit, match="2"):
        buildpkg.launch()
    assert "No 'fictional.toml' in" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("options", "args", "message"),
    [
        ("", ["-o", "build"], "must not be in"),
        ("doc = false", [], "Unknown buildpkg option 'doc'"),
        ('docs = "no"', [], "must be of type bool"),
        ("docs = ", [], "Invalid value"),
    ],
)
def test_buildpkg_launch_reports_user_errors(
    project: Path,
    runs: Runs,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    options: str,
    args: list[str],
    message: str,
) -> None:
    write_options(project, options)
    monkeypatch.setattr(sys, "argv", ["buildpkg", str(project), *args])
    with pytest.raises(SystemExit, match="2"):
        buildpkg.launch()
    err = capsys.readouterr().err
    assert "buildpkg: error: " in err
    assert message in err
    assert runs == []


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("", "name"),
        ('[project]\nversion = "1.0"', "name"),
        ('[project]\nname = "demo"\ndynamic = ["version"]', "version"),
    ],
)
def test_buildpkg_launch_needs_name_and_version(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    text: str,
    name: str,
) -> None:
    write(project / "pyproject.toml", text)
    monkeypatch.setattr(sys, "argv", ["buildpkg", str(project)])
    with pytest.raises(SystemExit, match="2"):
        buildpkg.launch()
    assert f"buildpkg: error: No '{name}' in" in capsys.readouterr().err


@pytest.mark.parametrize("subdir", ["missing", ""])
def test_buildpkg_launch_with_invalid_project_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    subdir: str,
) -> None:
    monkeypatch.setattr(sys, "argv", ["buildpkg", str(tmp_path / subdir)])
    with pytest.raises(SystemExit, match="2"):
        buildpkg.launch()
    assert "buildpkg: error: " in capsys.readouterr().err


@pytest.mark.parametrize(
    ("command", "name"),
    [
        ([sys.executable, "-m", "build", "-o", "x"], "build"),
        ([sys.executable, Path("demo", "setup_nt.py"), "build"], "setup_nt.py"),
        ([Path("sphinx-build"), "-b", "html"], "sphinx-build"),
        ("make images", "make images"),
    ],
)
def test_buildpkg_launch_reports_failed_command(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str | list[str | Path],
    name: str,
) -> None:
    def build(project_path: str | Path, **options: object) -> Never:
        raise subprocess.CalledProcessError(3, command)

    monkeypatch.setattr(buildpkg, "build", build)
    monkeypatch.setattr(sys, "argv", ["buildpkg", str(project)])
    with pytest.raises(SystemExit, match="1"):
        buildpkg.launch()
    assert capsys.readouterr().err == f"Error: {name} failed (3).\n"


def test_buildpkg_launch_keeps_the_traceback_of_other_errors(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def build(project_path: str | Path, **options: object) -> Never:
        raise ValueError("bug")

    monkeypatch.setattr(buildpkg, "build", build)
    monkeypatch.setattr(sys, "argv", ["buildpkg", str(project)])
    with pytest.raises(ValueError, match="bug"):
        buildpkg.launch()


def test_buildpkg_launch(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(project / "docs")
    write(project / "docs" / "proj" / "pyproject.toml", PYPROJECT)
    found = project.resolve()
    built = []

    def build(project_path: str | Path, **options: object) -> None:
        given = {k: v for k, v in options.items() if v is not None}
        built.append((project_path, given))

    monkeypatch.setattr(buildpkg, "build", build)
    monkeypatch.setattr(sys, "argv", ["buildpkg", "proj", "out"])
    with pytest.raises(SystemExit, match="2"):
        buildpkg.launch()
    assert "usage: buildpkg" in capsys.readouterr().err
    for args in (
        [],
        ["-o", "out"],
        ["proj", "--output-path", "out"],
        ["proj", "--no-docs", "--clean-zipped-dirs"],
        ["proj", "--docs", "--no-clean-zipped-dirs"],
        ["proj", "--no-sdist", "--no-wheel", "--no-winnt", "--winnt-docs"],
    ):
        monkeypatch.setattr(sys, "argv", ["buildpkg", *args])
        buildpkg.launch()
    assert built == [
        (found, {}),
        (found, {"output_path": "out"}),
        ("proj", {"output_path": "out"}),
        ("proj", {"docs": False, "clean_zipped_dirs": True}),
        ("proj", {"docs": True, "clean_zipped_dirs": False}),
        (
            "proj",
            {
                "sdist": False,
                "wheel": False,
                "winnt": False,
                "winnt_docs": True,
            },
        ),
    ]
