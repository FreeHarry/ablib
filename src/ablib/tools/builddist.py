"""Build all packages of a project into ``dist/<name>-<version>``.

The packages are the zipped documentation, sdist, wheel and, on Windows, the
app frozen with cx_Freeze, its zip file and its Inno Setup installer. Missing
parts are skipped.

Run ``uv run builddist`` in the project; flags such as ``--docs`` run only these
steps, ``--no-docs`` etc. leave steps out, ``--help`` lists all flags. It stops
at the first error. The settings are in the table ``[tool.ablib.builddist]`` of
the project's ``pyproject.toml``.
"""

import argparse
import contextlib
import importlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Any

IS_WINNT = os.name == "nt"
INNO_SETUP_EXE = "iscc"
DIST = "dist"
PYPROJECT_TOML = "pyproject.toml"
SETUP_ISS = "setup.iss"
STEPS = {
    "clean": "remove the old output of this version",
    "docs": "zip the documentation",
    "sdist": "build the source distribution",
    "wheel": "build the wheel",
    "win-app": "build the folder of the Windows app with cx_Freeze",
    "win-zip": "zip the app built last",
    "win-installer": "build the installer from the app built last",
}

type FileTable = dict[str, list[str]]

# ============================================================================ #
# Settings


@dataclass(frozen=True)
class Settings:
    """Settings of a project.

    ``files`` are placed beside the executable, ``zip_files`` in its
    :code:`library.zip`, below the package name. Both map a package or a folder
    of the project, which starts with a dot, to glob patterns.

    Arguments of the scripts can contain :code:`{output}`, the output folder,
    and those of ``win_app_post_scripts`` :code:`{app}`, the folder of the app.
    """

    root: Path
    name: str
    version: str
    has_app: bool = False
    skip_steps: list[str] = field(default_factory=list)
    docs_scripts: list[list[str]] = field(
        default_factory=lambda: [["docs/make.py"]]
    )
    docs_output: str = "docs/build/html"
    win_app_docs_dir: str = "docs"
    win_app_pre_scripts: list[list[str]] = field(default_factory=list)
    win_app_post_scripts: list[list[str]] = field(default_factory=list)
    win_installer_post_scripts: list[list[str]] = field(default_factory=list)
    files: FileTable = field(default_factory=dict)
    zip_files: FileTable = field(default_factory=dict)

    # ========== #

    def output_path(self, suffix: str = "") -> Path:
        """Return the output folder or, with ``suffix``, a package in it."""
        name = f"{self.name}-{self.version}"
        folder = self.root / DIST / name
        return folder / f"{name}{suffix}" if suffix else folder

    def can_build_app(self) -> bool:
        """Return `True` if there is a Windows app and this is Windows."""
        return IS_WINNT and self.has_app

    def can_build_installer(self) -> bool:
        """Return `True` if the app can be built and has an installer."""
        return self.can_build_app() and (self.root / SETUP_ISS).exists()


def find_root(start: Path) -> Path:
    """Return the nearest folder with ``pyproject.toml``, searching upwards.

    Raise :exc:`FileNotFoundError` if there is none.
    """
    start = start.resolve()
    for folder in (start, *start.parents):
        if (folder / PYPROJECT_TOML).is_file():
            return folder
    raise FileNotFoundError(f"No '{PYPROJECT_TOML}' in {start} or its parents!")


def _is_text_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _is_command_list(value: object) -> bool:
    return isinstance(value, list) and all(
        _is_text_list(v) and v for v in value
    )


def _is_file_table(value: object) -> bool:
    return isinstance(value, dict) and all(map(_is_text_list, value.values()))


def _is_step_list(value: object) -> bool:
    # A tuple, as nested lists can't be looked up in a dictionary
    return isinstance(value, list) and all(v in tuple(STEPS) for v in value)


SCRIPT_OPTIONS = (
    "docs-scripts",
    "win-app-pre-scripts",
    "win-app-post-scripts",
    "win-installer-post-scripts",
)
# Options of the table: check of the value and its description
OPTIONS = {
    "skip-steps": (_is_step_list, f"a list of: {', '.join(STEPS)}"),
    "docs-output": (lambda v: isinstance(v, str), "a string"),
    "win-app-docs-dir": (lambda v: isinstance(v, str), "a string"),
    **dict.fromkeys(
        SCRIPT_OPTIONS, (_is_command_list, "a list of non-empty string lists")
    ),
    "files": (_is_file_table, "a table of string lists"),
    "zip-files": (_is_file_table, "a table of string lists"),
}
# Options of cx_Freeze that `freeze` sets, with the builddist option to use
# instead; values in [tool.cxfreeze.build_exe] would override them
FREEZE_OPTIONS = {
    "build_exe": "",
    "path": "",
    "include_files": "files",
    "zip_includes": "zip-files",
}


def _get_table(parent: dict[str, Any], name: str) -> dict[str, Any]:
    table = parent.get(name, {})
    if not isinstance(table, dict):
        raise TypeError(f"'{name}' in {PYPROJECT_TOML} must be a table!")
    return table


def _check_freeze_options(cxfreeze: dict[str, Any]) -> None:
    def normalise(name: str) -> str:
        # Like cx_Freeze
        return name.lower().replace("-", "_")

    for command in cxfreeze:
        if normalise(command) != "build_exe":
            continue
        for name in _get_table(cxfreeze, command):
            if normalise(name) in FREEZE_OPTIONS:
                option = FREEZE_OPTIONS[normalise(name)]
                hint = f", use its option '{option}'" if option else ""
                raise ValueError(
                    f"cx_Freeze option '{name}' is set by builddist{hint}!"
                )


def check_removable(settings: Settings, folder: Path) -> None:
    """Raise :exc:`ValueError` if the folder isn't inside the project's dist.

    Links are followed, so they can't lead out of it.
    """
    dist = settings.root.resolve() / DIST
    if dist not in folder.resolve().parents:
        raise ValueError(f"{folder} isn't inside {dist}, it won't be removed!")


def read_settings(root: Path) -> Settings:
    """Read the settings from the project's ``pyproject.toml``.

    Raise :exc:`FileNotFoundError` if a script is missing, :exc:`TypeError` for
    values of a wrong type and :exc:`ValueError` for other mistakes.
    """
    text = (root / PYPROJECT_TOML).read_text(encoding="utf-8")
    pyproject = tomllib.loads(text)
    project = _get_table(pyproject, "project")
    if "version" in project.get("dynamic", []):
        raise ValueError(
            "A dynamic version isn't supported, set 'version' in [project]!"
        )
    for name in ("name", "version"):
        value = project.get(name, "")
        if not isinstance(value, str):
            raise TypeError(f"'{name}' in [project] must be a string!")
        if not value:
            raise ValueError(f"No '{name}' in [project]!")
    tool = _get_table(pyproject, "tool")
    _check_freeze_options(_get_table(tool, "cxfreeze"))
    table = _get_table(_get_table(tool, "ablib"), "builddist")
    for name, value in table.items():
        if name not in OPTIONS:
            raise ValueError(f"Unknown builddist option '{name}'!")
        is_valid, description = OPTIONS[name]
        if not is_valid(value):
            raise TypeError(f"builddist option '{name}' must be {description}!")
    settings = Settings(
        root,
        project["name"],
        project["version"],
        has_app="cxfreeze" in tool,
        **{name.replace("-", "_"): value for name, value in table.items()},
    )
    scripts = []
    for name in SCRIPT_OPTIONS:
        for script, *args in table.get(name, []):
            scripts.append(script)
            if name != "win-app-post-scripts" and "{app}" in " ".join(args):
                raise ValueError(f"builddist option '{name}' has no '{{app}}'!")
    for script in scripts:
        if not (root / script).is_file():
            raise FileNotFoundError(f"No script '{script}'!")
    # A wrong name or version could lead out of it
    check_removable(settings, settings.output_path())
    # Knows drives and both separators on any platform
    docs_dir = PureWindowsPath(settings.win_app_docs_dir)
    if docs_dir.anchor or not docs_dir.parts or ".." in docs_dir.parts:
        raise ValueError(
            "builddist option 'win-app-docs-dir' must be a folder in the app!"
        )
    return settings


# ============================================================================ #
# Helpers


def run(settings: Settings, *command: str | Path) -> None:
    """Run the command in the project; a failure raises an error."""
    print(f"$ {' '.join(map(str, command))}", flush=True)
    subprocess.run(command, cwd=settings.root, check=True)  # noqa: S603 - own tools


def run_scripts(
    settings: Settings, commands: list[list[str]], app: Path | None = None
) -> None:
    """Run the Python scripts, with the paths inserted into their arguments."""
    for script, *args in commands:
        args = [
            arg.replace("{output}", str(settings.output_path())) for arg in args
        ]
        if app:
            args = [arg.replace("{app}", str(app)) for arg in args]
        run(settings, sys.executable, script, *args)


def remove(
    settings: Settings, folder: Path, *, ignore_errors: bool = False
) -> None:
    """Remove the folder in the project's dist, if it exists.

    Raise :exc:`ValueError` for any other folder.
    """
    check_removable(settings, folder)
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=ignore_errors)


def find_files(
    settings: Settings, table: FileTable, *, zipped: bool = False
) -> list[tuple[Path, Path]]:
    """Return the data files as (source, destination).

    Raise :exc:`FileNotFoundError` if a package, a folder or files are missing.
    """
    root = settings.root
    found = []
    for name, patterns in table.items():
        folder = root / name if name.startswith(".") else root / "src" / name
        if not folder.is_dir():
            spec = (
                importlib.util.find_spec(name) if name.isidentifier() else None
            )
            if spec is None or not spec.submodule_search_locations:
                raise FileNotFoundError(f"No package or folder '{name}'!")
            folder = Path(spec.submodule_search_locations[0])
        for pattern in patterns:
            files = [path for path in folder.glob(pattern) if path.is_file()]
            if not files:
                raise FileNotFoundError(f"No files '{pattern}' in '{name}'!")
            for path in sorted(files):
                target = path.relative_to(folder)
                found.append((path, Path(name, target) if zipped else target))
    return found


# ============================================================================ #
# Documentation, sdist and wheel


def make_docs(settings: Settings) -> Path | None:
    """Build the documentation; return its folder, `None` without docs.

    The scripts themselves must remove their old output. Raise
    :exc:`FileNotFoundError` if there is no output.
    """
    scripts = [settings.root / script for script, *_ in settings.docs_scripts]
    # Only the default script can be missing, see `read_settings`
    if not scripts or not all(script.exists() for script in scripts):
        return None
    html = settings.root / settings.docs_output
    run_scripts(settings, settings.docs_scripts)
    if not html.is_dir():
        raise FileNotFoundError(f"No documentation in {html}!")
    return html


def zip_docs(settings: Settings, html: Path | None) -> None:
    """Zip the documentation in the folder ``html``."""
    if html is None:
        print("Skip the documentation: no script builds it.")
        return
    shutil.make_archive(str(settings.output_path("-docs")), "zip", html)


def build_source(settings: Settings, kinds: Sequence[str]) -> None:
    """Build sdist, wheel or both; both means the wheel from the sdist."""
    flags = [f"--{kinds[0]}"] if len(kinds) == 1 else []
    command = ["uv", "build", "--no-create-gitignore", *flags]
    run(settings, *command, "--out-dir", settings.output_path())


# ============================================================================ #
# Windows app


def freeze(settings: Settings, target: Path) -> None:
    """Freeze the app into ``target``; ``[tool.cxfreeze]`` has the options."""
    # Imported dynamically, as it is only installed on Windows
    cx_freeze = importlib.import_module("cx_Freeze")
    # Without builddist.exe, which is in the path and has a '__main__' module
    folders = [path for path in sys.path if Path(path).is_dir()]
    options = {
        "build_exe": str(target),
        "path": ["src", *folders],
        "include_files": find_files(settings, settings.files),
        "zip_includes": find_files(settings, settings.zip_files, zipped=True),
    }
    with contextlib.chdir(settings.root):
        cx_freeze.setup(script_args=["build"], options={"build_exe": options})


def build_win_app(settings: Settings, html: Path | None) -> None:
    """Build the folder of the Windows app with the documentation ``html``.

    After an error, there is no folder, so that no incomplete app gets packed.
    """
    if not settings.can_build_app():
        print("Skip the Windows app: not on Windows or no [tool.cxfreeze].")
        return
    app = settings.output_path() / "win-app"
    remove(settings, app)
    run_scripts(settings, settings.win_app_pre_scripts)
    try:
        freeze(settings, app)
        if html:
            shutil.copytree(html, app / settings.win_app_docs_dir)
        run_scripts(settings, settings.win_app_post_scripts, app)
    except BaseException:
        remove(settings, app, ignore_errors=True)
        raise


def find_win_app(settings: Settings) -> Path:
    """Return the folder of the app built last.

    Raise :exc:`FileNotFoundError` if the app isn't built yet.
    """
    app = settings.output_path() / "win-app"
    if not app.is_dir():
        raise FileNotFoundError(f"No app in {app}, build it with --win-app!")
    return app


def build_win_zip(settings: Settings) -> None:
    """Zip the app built last."""
    if not settings.can_build_app():
        print("Skip the zip file of the Windows app: no Windows app.")
        return
    app = find_win_app(settings)
    shutil.make_archive(str(settings.output_path("-win-app")), "zip", app)


def build_win_installer(settings: Settings) -> None:
    """Build the installer from the app built last.

    ``setup.iss`` gets no arguments, so that it also compiles in Inno Setup: it
    reads the version from ``pyproject.toml`` and must use the same folders.
    """
    if not settings.can_build_installer():
        print(f"Skip the Windows installer: no Windows app or '{SETUP_ISS}'.")
        return
    find_win_app(settings)
    run(settings, INNO_SETUP_EXE, SETUP_ISS)
    run_scripts(settings, settings.win_installer_post_scripts)


# ============================================================================ #
# Entry point


def find_obstacle(settings: Settings, steps: Sequence[str]) -> str:
    """Return a message about what prevents the steps, empty if nothing."""
    needs_app = ("win-zip" in steps and settings.can_build_app()) or (
        "win-installer" in steps and settings.can_build_installer()
    )
    if "clean" in steps and needs_app and "win-app" not in steps:
        return (
            "'clean' would remove the app that is to be packed, add --win-app "
            "or --no-clean"
        )
    if (
        "win-app" in steps
        and settings.can_build_app()
        and importlib.util.find_spec("cx_Freeze") is None
    ):
        return "cx_Freeze isn't installed, add 'cx-freeze' to the group 'dev'"
    if (
        "win-installer" in steps
        and settings.can_build_installer()
        and not shutil.which(INNO_SETUP_EXE)
    ):
        return f"Inno Setup ({INNO_SETUP_EXE}) is not on $PATH"
    return ""


def build(settings: Settings, steps: Sequence[str]) -> None:
    """Run the steps in their fixed order.

    A failure raises :exc:`OSError`, :exc:`ValueError` or
    :exc:`subprocess.CalledProcessError`.
    """
    if "clean" in steps:
        remove(settings, settings.output_path())
    if steps == ["clean"]:
        return
    settings.output_path().mkdir(parents=True, exist_ok=True)
    html = None
    if "docs" in steps or ("win-app" in steps and settings.can_build_app()):
        html = make_docs(settings)
    if "docs" in steps:
        zip_docs(settings, html)
    if kinds := [name for name in ("sdist", "wheel") if name in steps]:
        build_source(settings, kinds)
    if "win-app" in steps:
        build_win_app(settings, html)
    if "win-zip" in steps:
        build_win_zip(settings)
    if "win-installer" in steps:
        build_win_installer(settings)


def main(argv: list[str] | None = None) -> int:
    """Run the chosen steps in the current project; return the exit code."""
    parser = argparse.ArgumentParser(
        prog=Path(__file__).stem,
        description="Build all packages or chosen ones; --no-... omits one.",
        epilog="Settings: [tool.ablib.builddist] in pyproject.toml.",
    )
    for name, text in STEPS.items():
        parser.add_argument(
            f"--{name}",
            dest=name,
            action=argparse.BooleanOptionalAction,
            help=text,
        )
    flags = vars(parser.parse_args(argv))
    try:
        settings = read_settings(find_root(Path.cwd()))
    except (OSError, TypeError, ValueError) as err:
        parser.error(str(err))
    steps = [name for name in STEPS if flags[name]]
    if not steps:
        steps = [
            name
            for name in STEPS
            if flags[name] is None and name not in settings.skip_steps
        ]
    if not steps:
        parser.error("nothing to build")
    if message := find_obstacle(settings, steps):
        parser.error(message)
    try:
        build(settings, steps)
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        print(f"FAILED: {err}", file=sys.stderr)
        return 1
    text = "removed" if steps == ["clean"] else "the packages are in"
    print(f"OK: {text} {settings.output_path()}")
    return 0


def launch() -> None:
    """Run as command line tool."""
    sys.exit(main())


# ============================================================================ #

if __name__ == "__main__":
    launch()
