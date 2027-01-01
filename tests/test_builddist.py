"""Tests for :mod:`ablib.tools.builddist`; all external tools are faked."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ablib.tools import builddist

PYPROJECT = """\
[project]
name = "demo"
version = "1.0"

[tool.ablib.builddist]
win-app-pre-scripts = [["dev/fetch.py", "all"]]
files = {"." = ["*.md"]}
"""
OUTPUT = Path("dist", "demo-1.0")

# ============================================================================ #
# Fixtures and helpers


def write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a fictional project without docs and app, not on Windows."""
    root = tmp_path / "demo"
    write(root / "pyproject.toml", PYPROJECT)
    write(root / "CHANGELOG.md")
    write(root / "dev" / "fetch.py")
    monkeypatch.setattr(builddist, "IS_WINNT", False)
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def app(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Turn the project into an app with docs and installer, on Windows."""
    monkeypatch.setattr(builddist, "IS_WINNT", True)
    write(project / "pyproject.toml", f"{PYPROJECT}\n[tool.cxfreeze]\n")
    write(project / "setup.iss")
    write(project / "docs" / "make.py")


@pytest.fixture
def calls(project: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Fake all tools; return the calls of those that ran."""
    names: list[str] = []

    def run(command: tuple[str | Path, ...], **_kwargs: object) -> None:
        program, *args = (
            str(part).replace(str(project), "") for part in command
        )
        if args[0].endswith(".py"):
            program, *args = args
        if program == "docs/make.py":
            write(project / "docs" / "build" / "html" / "index.html")
        elif program == "uv":
            assert command[-1] == project / OUTPUT
            args = args[2:-2]
        elif program == "iscc":
            assert args == ["setup.iss"]
            args = []
        names.append(" ".join([program, *args]))

    def freeze(options: dict[str, dict[str, Any]], **_kwargs: object) -> None:
        names.append("freeze")
        assert Path.cwd() == project
        assert set(options["build_exe"]) == set(builddist.FREEZE_OPTIONS)
        [(source, target)] = options["build_exe"]["include_files"]
        assert (source.name, target) == ("CHANGELOG.md", Path("CHANGELOG.md"))
        folder = Path(options["build_exe"]["build_exe"])
        assert folder == project / OUTPUT / "win-app"
        folder.mkdir()

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(
        importlib, "import_module", lambda _name: SimpleNamespace(setup=freeze)
    )
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: name)
    monkeypatch.setattr(shutil, "which", lambda name: name)
    return names


# ============================================================================ #
# Steps


@pytest.mark.usefixtures("app")
def test_builds_everything_in_order(calls: list[str], project: Path) -> None:
    write(project / OUTPUT / "old.txt")
    assert builddist.main([]) == 0
    assert calls == [
        "docs/make.py",
        "uv",
        "dev/fetch.py all",
        "freeze",
        "iscc",
    ]
    assert {path.name for path in (project / OUTPUT).iterdir()} == {
        "demo-1.0-docs.zip",
        "demo-1.0-win-app.zip",
        "win-app",
    }
    assert (project / OUTPUT / "win-app" / "docs" / "index.html").exists()
    assert not (project / "build").exists()


@pytest.mark.usefixtures("app", "calls")
def test_docs_go_to_another_folder_of_the_app(project: Path) -> None:
    text = PYPROJECT.replace("files = ", 'win-app-docs-dir = "a/b"\nfiles = ')
    write(project / "pyproject.toml", f"{text}\n[tool.cxfreeze]\n")
    assert builddist.main(["--win-app"]) == 0
    app = project / OUTPUT / "win-app"
    assert (app / "a" / "b" / "index.html").exists()
    assert not (app / "docs").exists()


@pytest.mark.usefixtures("app", "calls")
def test_app_is_not_searched_in_the_launcher(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher = write(project / "builddist.exe")
    folder = project / "site-packages"
    folder.mkdir()
    monkeypatch.setattr(sys, "path", [str(launcher), str(folder)])
    paths = []

    def freeze(options: dict[str, dict[str, Any]], **_kwargs: object) -> None:
        paths.extend(options["build_exe"]["path"])
        Path(options["build_exe"]["build_exe"]).mkdir()

    monkeypatch.setattr(
        importlib, "import_module", lambda _name: SimpleNamespace(setup=freeze)
    )
    assert builddist.main(["--win-app"]) == 0
    assert paths == ["src", str(folder)]


def test_skips_missing_parts(calls: list[str]) -> None:
    assert builddist.main([]) == 0
    assert calls == ["uv"]


def test_builds_from_a_subfolder(
    calls: list[str], project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(project / "dev")
    assert builddist.main([]) == 0
    assert calls == ["uv"]


@pytest.mark.usefixtures("app")
def test_skips_app_and_installer_outside_windows(
    calls: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(builddist, "IS_WINNT", False)
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    assert builddist.main(["--win-app", "--win-zip", "--win-installer"]) == 0
    assert calls == []


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        (["--docs"], ["docs/make.py"]),
        (["--sdist"], ["uv --sdist"]),
        (["--wheel"], ["uv --wheel"]),
        (["--wheel", "--sdist"], ["uv"]),
        (["--win-app"], ["docs/make.py", "dev/fetch.py all", "freeze"]),
        (["--win-zip"], []),
        (["--win-installer"], ["iscc"]),
        (["--win-installer", "--no-docs"], ["iscc"]),
    ],
)
def test_flags_run_single_steps(
    calls: list[str], project: Path, flags: list[str], expected: list[str]
) -> None:
    (project / OUTPUT / "win-app").mkdir(parents=True)
    old = write(project / OUTPUT / "old.txt")
    assert builddist.main(flags) == 0
    assert calls == expected
    assert old.exists()


@pytest.mark.usefixtures("app", "calls")
@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        (["--win-app"], {"win-app"}),
        (["--win-app", "--win-zip"], {"win-app", "demo-1.0-win-app.zip"}),
    ],
)
def test_app_is_only_zipped_on_request(
    project: Path, flags: list[str], expected: set[str]
) -> None:
    assert builddist.main(flags) == 0
    assert {path.name for path in (project / OUTPUT).iterdir()} == expected


@pytest.mark.usefixtures("app")
def test_negated_flags_leave_steps_out(
    calls: list[str], project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Inno Setup isn't needed without the installer
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    write(project / OUTPUT / "old.txt")
    flags = ["--no-docs", "--no-wheel", "--no-win-installer"]
    assert builddist.main(flags) == 0
    # The app gets its documentation in any case
    assert calls == ["docs/make.py", "uv --sdist", "dev/fetch.py all", "freeze"]
    assert {path.name for path in (project / OUTPUT).iterdir()} == {
        "demo-1.0-win-app.zip",
        "win-app",
    }


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    ("flags", "expected", "is_emptied"),
    [
        # The app gets its documentation in any case
        (
            [],
            ["docs/make.py", "uv --wheel", "dev/fetch.py all", "freeze"],
            True,
        ),
        (["--no-win-app"], ["uv --wheel"], True),
        (["--no-win-app", "--no-clean"], ["uv --wheel"], False),
        (["--sdist"], ["uv --sdist"], False),
    ],
)
def test_settings_skip_steps(
    calls: list[str],
    project: Path,
    flags: list[str],
    expected: list[str],
    is_emptied: bool,
) -> None:
    skipped = '["docs", "sdist", "win-zip", "win-installer"]'
    text = PYPROJECT.replace("files = ", f"skip-steps = {skipped}\nfiles = ")
    write(project / "pyproject.toml", f"{text}\n[tool.cxfreeze]\n")
    old = write(project / OUTPUT / "old.txt")
    assert builddist.main(flags) == 0
    assert calls == expected
    assert old.exists() is not is_emptied
    assert not list((project / OUTPUT).glob("*.zip"))


def test_settings_skip_the_clean_step(calls: list[str], project: Path) -> None:
    text = PYPROJECT.replace("files = ", 'skip-steps = ["clean"]\nfiles = ')
    write(project / "pyproject.toml", text)
    old = write(project / OUTPUT / "old.txt")
    assert builddist.main([]) == 0
    assert calls == ["uv"]
    assert old.exists()


def test_skipping_all_steps_is_a_usage_error(
    calls: list[str], project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = PYPROJECT.replace(
        "files = ", f"skip-steps = {list(builddist.STEPS)}\nfiles = "
    )
    write(project / "pyproject.toml", text)
    with pytest.raises(SystemExit, match="2"):
        builddist.main([])
    assert "nothing to build" in capsys.readouterr().err
    assert calls == []


@pytest.mark.usefixtures("app")
def test_clean_only_removes_the_output_of_this_version(
    calls: list[str], project: Path
) -> None:
    write(project / OUTPUT / "win-app" / "old.txt")
    other = write(project / "dist" / "demo-0.9" / "old.txt")
    assert builddist.main(["--clean"]) == 0
    assert not (project / OUTPUT).exists()
    assert other.exists()
    assert builddist.main(["--clean"]) == 0
    assert calls == []


def test_clean_before_chosen_steps(calls: list[str], project: Path) -> None:
    old = write(project / OUTPUT / "old.txt")
    assert builddist.main(["--clean", "--wheel"]) == 0
    assert calls == ["uv --wheel"]
    assert not old.exists()


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "flags",
    [
        ["--no-win-app"],
        ["--clean", "--win-zip"],
        ["--clean", "--win-installer"],
    ],
)
def test_clean_keeps_an_app_that_is_to_be_packed(
    calls: list[str],
    project: Path,
    capsys: pytest.CaptureFixture[str],
    flags: list[str],
) -> None:
    old = write(project / OUTPUT / "win-app" / "demo.exe")
    with pytest.raises(SystemExit, match="2"):
        builddist.main(flags)
    assert "add --win-app or --no-clean" in capsys.readouterr().err
    assert calls == []
    assert old.exists()


@pytest.mark.usefixtures("app")
def test_packs_the_existing_app_without_clean(
    calls: list[str], project: Path
) -> None:
    write(project / OUTPUT / "win-app" / "demo.exe")
    assert builddist.main(["--no-win-app", "--no-clean"]) == 0
    assert calls == ["docs/make.py", "uv", "iscc"]
    assert (project / OUTPUT / "demo-1.0-win-app.zip").exists()


@pytest.mark.usefixtures("project")
def test_failed_clean_is_reported(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(builddist, "remove", fail)
    assert builddist.main(["--clean"]) == 1
    assert "FAILED: in use" in capsys.readouterr().err


def test_leaves_old_docs_to_their_script(
    calls: list[str], project: Path
) -> None:
    old = write(project / "docs" / "build" / "html" / "old.html")
    write(project / "docs" / "make.py")
    assert builddist.main(["--docs"]) == 0
    assert calls == ["docs/make.py"]
    assert old.exists()


# ============================================================================ #
# Scripts


def test_docs_scripts_run_in_order(calls: list[str], project: Path) -> None:
    write(project / "docs" / "make.py")
    option = """\
docs-scripts = [["dev/fetch.py"], ["docs/make.py", "de", "--log={output}"]]
"""
    text = PYPROJECT.replace("files = ", f"{option}files = ")
    write(project / "pyproject.toml", text)
    assert builddist.main(["--docs"]) == 0
    assert calls == [
        "dev/fetch.py",
        f"docs/make.py de --log={Path('/', OUTPUT)}",
    ]


def test_empty_docs_scripts_build_no_docs(
    calls: list[str], project: Path
) -> None:
    write(project / "docs" / "make.py")
    text = PYPROJECT.replace("files = ", "docs-scripts = []\nfiles = ")
    write(project / "pyproject.toml", text)
    assert builddist.main(["--docs"]) == 0
    assert calls == []


def add_post_scripts(project: Path) -> None:
    """Let a script run after the app and one after the installer."""
    write(project / "dev" / "sign.py")
    options = """\
win-app-post-scripts = [["dev/sign.py", "{app}"], ["dev/sign.py", "{output}"]]
win-installer-post-scripts = [["dev/sign.py", "--in={output}"]]
"""
    text = PYPROJECT.replace("files = ", f"{options}files = ")
    write(project / "pyproject.toml", f"{text}\n[tool.cxfreeze]\n")


@pytest.mark.usefixtures("app")
def test_scripts_run_after_app_and_installer(
    calls: list[str], project: Path
) -> None:
    add_post_scripts(project)
    assert builddist.main(["--win-app", "--win-installer"]) == 0
    output = str(Path("/", OUTPUT))
    assert calls == [
        "docs/make.py",
        "dev/fetch.py all",
        "freeze",
        f"dev/sign.py {Path(output, 'win-app')}",
        f"dev/sign.py {output}",
        "iscc",
        f"dev/sign.py --in={output}",
    ]


@pytest.mark.usefixtures("app")
def test_scripts_only_run_with_their_step(
    calls: list[str], project: Path
) -> None:
    add_post_scripts(project)
    (project / OUTPUT / "win-app").mkdir(parents=True)
    assert builddist.main(["--win-installer"]) == 0
    assert calls == ["iscc", f"dev/sign.py --in={Path('/', OUTPUT)}"]


@pytest.mark.usefixtures("app", "calls")
def test_failed_script_leaves_no_incomplete_app(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_post_scripts(project)
    fake = subprocess.run

    def run(command: tuple[str | Path, ...], **_kwargs: object) -> None:
        if "dev/sign.py" in command:
            assert (project / OUTPUT / "win-app").exists()
            raise subprocess.CalledProcessError(3, command)
        fake(command)

    monkeypatch.setattr(subprocess, "run", run)
    assert builddist.main(["--win-app"]) == 1
    assert not (project / OUTPUT / "win-app").exists()


# ============================================================================ #
# Errors


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    ("module", "function", "message"),
    [
        (shutil, "which", "Inno Setup"),
        (importlib.util, "find_spec", "cx-freeze"),
    ],
)
def test_missing_tool_is_found_before_the_build(
    calls: list[str],
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    module: object,
    function: str,
    message: str,
) -> None:
    monkeypatch.setattr(module, function, lambda _name: None)
    with pytest.raises(SystemExit, match="2"):
        builddist.main([])
    assert message in capsys.readouterr().err
    assert calls == []
    assert not (project / OUTPUT).exists()


@pytest.mark.usefixtures("project")
def test_leaving_out_all_steps_is_a_usage_error() -> None:
    with pytest.raises(SystemExit, match="2"):
        builddist.main([f"--no-{name}" for name in builddist.STEPS])


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("flag", ["--win-zip", "--win-installer"])
def test_zip_and_installer_need_the_app(
    calls: list[str], capsys: pytest.CaptureFixture[str], flag: str
) -> None:
    assert builddist.main([flag]) == 1
    assert calls == []
    assert "--win-app" in capsys.readouterr().err


@pytest.mark.usefixtures("calls")
def test_docs_script_without_output_is_an_error(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / "dev" / "site.py")
    text = PYPROJECT.replace(
        "files = ", 'docs-scripts = [["dev/site.py"]]\nfiles = '
    )
    write(project / "pyproject.toml", text)
    assert builddist.main(["--docs"]) == 1
    assert "No documentation in" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "version"),
    [("demo", "1.0/../../src"), ("../../other", "1.0")],
)
def test_output_outside_dist_is_a_usage_error(
    calls: list[str],
    project: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
    version: str,
) -> None:
    source = write(project / "src" / "main.py")
    text = PYPROJECT.replace('"demo"', f'"{name}"').replace("1.0", version)
    write(project / "pyproject.toml", text)
    with pytest.raises(SystemExit, match="2"):
        builddist.main([])
    assert "won't be removed" in capsys.readouterr().err
    assert calls == []
    assert source.exists()


@pytest.mark.parametrize("name", ["src", ".", "..", "dist", "dist/../src"])
def test_only_folders_in_dist_can_be_removed(project: Path, name: str) -> None:
    source = write(project / "src" / "main.py")
    settings = builddist.read_settings(project)
    with pytest.raises(ValueError, match="won't be removed"):
        builddist.remove(settings, project / name)
    assert source.exists()


def test_links_out_of_dist_are_not_followed(project: Path) -> None:
    source = write(project / "src" / "demo-1.0" / "main.py")
    settings = builddist.read_settings(project)
    try:
        (project / "dist").symlink_to(project / "src", target_is_directory=True)
    except OSError:
        pytest.skip("Windows allows links only to some users")
    with pytest.raises(ValueError, match="won't be removed"):
        builddist.remove(settings, settings.output_path())
    assert source.exists()


@pytest.mark.usefixtures("project")
def test_failing_tool_stops_the_build(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(command: tuple[str, ...], **_kwargs: object) -> None:
        raise subprocess.CalledProcessError(3, command)

    monkeypatch.setattr(subprocess, "run", fail)
    assert builddist.main([]) == 1
    captured = capsys.readouterr()
    assert "FAILED" in captured.err
    assert "Skip the Windows app" not in captured.out


# ============================================================================ #
# Settings


def test_defaults_of_the_settings(project: Path) -> None:
    text = '[project]\nname = "demo"\nversion = "1.0"\n'
    write(project / "pyproject.toml", text)
    settings = builddist.read_settings(project)
    assert settings == builddist.Settings(project, "demo", "1.0")
    assert not settings.has_app


@pytest.mark.usefixtures("app")
def test_reads_all_settings(project: Path) -> None:
    write(project / "dev" / "site.py")
    write(
        project / "pyproject.toml",
        """\
[project]
name = "demo"
version = "1.0"

[[tool.cxfreeze.executables]]
script = "src/demo/__main__.py"

[tool.cxfreeze.build_exe]
excludes = ["tkinter"]
zip-include-packages = ["*"]

[tool.ablib.builddist]
skip-steps = ["win-zip"]
docs-scripts = [["dev/fetch.py"], ["dev/site.py", "html"]]
docs-output = "docs/build/site"
win-app-docs-dir = "manual"
win-app-pre-scripts = [["dev/fetch.py"]]
win-app-post-scripts = [["dev/fetch.py", "{app}"]]
win-installer-post-scripts = [["dev/fetch.py", "{output}"]]

[tool.ablib.builddist.files]
"." = ["*.md"]
demo = ["*.ico"]

[tool.ablib.builddist.zip-files]
ablib = ["resources/images/**"]
""",
    )
    assert builddist.read_settings(project) == builddist.Settings(
        project,
        "demo",
        "1.0",
        has_app=True,
        skip_steps=["win-zip"],
        docs_scripts=[["dev/fetch.py"], ["dev/site.py", "html"]],
        docs_output="docs/build/site",
        win_app_docs_dir="manual",
        win_app_pre_scripts=[["dev/fetch.py"]],
        win_app_post_scripts=[["dev/fetch.py", "{app}"]],
        win_installer_post_scripts=[["dev/fetch.py", "{output}"]],
        files={".": ["*.md"], "demo": ["*.ico"]},
        zip_files={"ablib": ["resources/images/**"]},
    )


@pytest.mark.parametrize(
    ("option", "message"),
    [
        ('doc-script = "x.py"', "Unknown builddist option 'doc-script'"),
        ('skip-steps = ["zip"]', "must be a list of: clean, docs"),
        ('skip-steps = "docs"', "must be a list of: clean, docs"),
        ('skip-steps = [["docs"]]', "must be a list of: clean, docs"),
        ('docs-script = "dev/fetch.py"', "Unknown builddist option"),
        ('docs-scripts = "dev/fetch.py"', "must be a list of"),
        ('docs-scripts = ["dev/fetch.py"]', "must be a list of"),
        ('docs-scripts = [["docs/no.py"]]', "No script 'docs/no.py'"),
        ('docs-scripts = [["dev/fetch.py", "{app}"]]', "no '{app}'"),
        ("docs-output = 1", "must be a string"),
        ("win-app-docs-dir = false", "must be a string"),
        ('win-app-docs-dir = ""', "'win-app-docs-dir' must be"),
        ('win-app-docs-dir = "../docs"', "'win-app-docs-dir' must be"),
        ('win-app-docs-dir = "/docs"', "'win-app-docs-dir' must be"),
        ("win-app-docs-dir = 'C:docs'", "'win-app-docs-dir' must be"),
        ('win-app-pre-scripts = ["dev/fetch.py"]', "must be a list of"),
        ("win-app-post-scripts = [[]]", "must be a list of"),
        ('win-app-pre-scripts = [["dev/no.py"]]', "No script 'dev/no.py'"),
        ('win-app-post-scripts = [["dev/no.py"]]', "No script 'dev/no.py'"),
        ('win-installer-post-scripts = [["dev/no.py"]]', "No script"),
        ('win-app-pre-scripts = [["dev/fetch.py", "{app}"]]', "no '{app}'"),
        ('files = ["*.md"]', "'files' must be"),
        ('zip-files = {demo = "*.svg"}', "'zip-files' must be"),
        ("files = ", "Invalid value"),
        ("[tool.cxfreeze]\nbuild_exe = 1", "'build_exe' in"),
        ('[tool.cxfreeze.build_exe]\nbuild-exe = "src"', "'build-exe' is set"),
        ("[tool.cxfreeze.build_exe]\npath = []", "'path' is set"),
        ("[tool.cxfreeze.build-exe]\ninclude_files = []", "option 'files'"),
        ("[tool.cxfreeze.Build_Exe]\nZip-Includes = []", "option 'zip-files'"),
    ],
)
def test_wrong_settings_are_usage_errors(
    calls: list[str],
    project: Path,
    capsys: pytest.CaptureFixture[str],
    option: str,
    message: str,
) -> None:
    old = write(project / OUTPUT / "old.txt")
    table = PYPROJECT.partition("win-app-pre-scripts")[0]
    write(project / "pyproject.toml", f"{table}{option}\n")
    with pytest.raises(SystemExit, match="2"):
        builddist.main([])
    assert message in capsys.readouterr().err
    assert calls == []
    assert old.exists()


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ('version = "1.0"', "", "No 'version'"),
        ('version = "1.0"', 'dynamic = ["version"]', "A dynamic version"),
        ('"1.0"', '""', "No 'version'"),
        ('"1.0"', "1.0", "'version' in [project] must be a string"),
        ('"demo"', '""', "No 'name'"),
        ('"demo"', "1", "'name' in [project] must be a string"),
        (PYPROJECT, "project = 1", "'project' in"),
        ("[tool.ablib.builddist]", "[[tool]]", "'tool' in"),
        ("[tool.ablib.builddist]", "[tool]\nablib = 1", "'ablib' in"),
        ("[tool.ablib.builddist]", "[[tool.ablib.builddist]]", "'builddist'"),
        ("[tool.ablib.builddist]", "[tool]\ncxfreeze = 1", "'cxfreeze' in"),
    ],
)
def test_wrong_project_or_tables_are_usage_errors(
    calls: list[str],
    project: Path,
    capsys: pytest.CaptureFixture[str],
    old: str,
    new: str,
    message: str,
) -> None:
    kept = write(project / OUTPUT / "old.txt")
    write(project / "pyproject.toml", PYPROJECT.replace(old, new))
    with pytest.raises(SystemExit, match="2"):
        builddist.main([])
    assert message in capsys.readouterr().err
    assert calls == []
    assert kept.exists()


def test_missing_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(builddist, "PYPROJECT_TOML", "fictional.toml")
    with pytest.raises(FileNotFoundError, match=r"No 'fictional\.toml'"):
        builddist.find_root(tmp_path)


# ============================================================================ #
# Data files


def test_finds_files_of_packages_and_folders(project: Path) -> None:
    mo_file = write(project / "src/demo/locale/de/demo.mo")
    write(mo_file.with_suffix(".po"))
    settings = builddist.read_settings(project)
    table = {".": ["*.md"], "demo": ["locale/**/*.mo"]}
    target = Path("locale", "de", "demo.mo")
    assert builddist.find_files(settings, table) == [
        (project / "CHANGELOG.md", Path("CHANGELOG.md")),
        (mo_file, target),
    ]
    table = {"demo": ["locale/**/*.mo"]}
    zipped = builddist.find_files(settings, table, zipped=True)
    assert zipped == [(mo_file, Path("demo") / target)]


def test_finds_files_of_installed_packages(project: Path) -> None:
    settings = builddist.read_settings(project)
    table = {"pytest": ["py.typed"]}
    [(source, target)] = builddist.find_files(settings, table)
    assert source == Path(pytest.__file__).parent / "py.typed"
    assert target == Path("py.typed")


@pytest.mark.parametrize(
    "table", [{"no_such_package": ["*"]}, {"./missing": ["*"]}, {".": ["*.x"]}]
)
def test_missing_data_files_are_an_error(
    project: Path, table: dict[str, list[str]]
) -> None:
    settings = builddist.read_settings(project)
    with pytest.raises(FileNotFoundError):
        builddist.find_files(settings, table)
