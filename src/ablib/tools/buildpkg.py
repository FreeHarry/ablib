"""Build the distribution collection of a project.

The collection contains the HTML documentation, sdist and wheel, and on Windows
the executable package and its installer. The sdist and wheel of :mod:`ablib`
are added if the project depends on it.

It uses the following files in the project directory:

- ``pyproject.toml`` (required)
- ``setup_nt.py`` (optional, freezes the Windows app into the dir :code:`build`)
- ``setup.iss`` (optional, the Inno Setup script of the Windows installer)
- ``docs/make.py`` (optional, the :code:`builddoc` config file)

Run build::

    buildpkg [PROJECT_PATH] [OPTIONS]

Without a project path, the nearest ``pyproject.toml`` in the current directory
or its parents determines the project. The packages go to the subdir
``<name>-<version>`` of the output path, which is emptied first.

``--output-path`` is relative to the project and ``dist-pkg`` by default.
Paths where the build would delete packages or sources are rejected.

A project can set its own defaults in ``pyproject.toml``::

    [tool.ablib.buildpkg]
    output-path = "dist-pkg"

    # Outputs
    docs = true                 # dir and zip file of the documentation
    sdist = true                # also of ablib, if required
    wheel = true                # also of ablib, if required
    winnt = true                # dir and zip file of the Windows app
    installer = true            # Windows installer (Inno Setup)

    winnt-docs = false          # add the documentation to the Windows app
    clean-zipped-dirs = false   # remove the dirs after zipping them

The command line wins. Each switch has two forms there, e.g. ``--docs`` and
``--no-docs``.
"""

import argparse
import functools
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import types
import typing as t
from contextlib import contextmanager
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

import ablib
from ablib.etc import StrPath
from ablib.tools import builddoc

OUTPUT_PATH = Path("dist-pkg")
IS_WINNT = os.name == "nt"

# Options of the table [tool.ablib.buildpkg] in pyproject.toml
DEFAULT_OPTIONS = {
    "output-path": str(OUTPUT_PATH),
    "docs": True,
    "sdist": True,
    "wheel": True,
    "winnt": True,
    "installer": True,
    "winnt-docs": False,
    "clean-zipped-dirs": False,
}

# Files in the project directory; only pyproject.toml is required.
PYPROJECT_TOML = Path("pyproject.toml")
SETUP_NT_PY = Path("setup_nt.py")
SETUP_ISS = Path("setup.iss")
DOCS_DIR = Path("docs")
DOCS_MAKE_PY = Path(DOCS_DIR, "make.py")

# Temporary directories in the project, deleted after each build
BUILD_DIRS = ("build", "dist")

# Entries that identify a source directory, which must not be deleted
SOURCE_MARKERS = (str(PYPROJECT_TOML), ".git")

# Must match the output dir set in 'setup.iss' (Inno Setup script). The
# installer is moved from there to the output path.
INSTALLER_MARKER = "-setup-x64"
INSTALLER_DIR = f"build{INSTALLER_MARKER}"
INNO_SETUP_EXE = "iscc.exe"

# ============================================================================ #
# Functions to retrieve information from project files. Note, that these
# functions are memoized to fasten repeated access.


def find_project_path(start: Path) -> Path:
    """Return the nearest directory with ``pyproject.toml``, searching upwards.

    Raise :exc:`FileNotFoundError` if neither ``start`` nor its parents have it.
    """
    start = start.resolve()
    for path in (start, *start.parents):
        if Path(path, PYPROJECT_TOML).is_file():
            return path
    raise FileNotFoundError(f"No '{PYPROJECT_TOML}' in {start} or its parents!")


@functools.cache
def read_pyproject_toml(project_path: Path) -> dict[str, t.Any]:
    """Return the content of ``pyproject.toml`` as a dict.

    Dynamic fields aren't resolved.
    """
    tomlfile = Path(project_path, PYPROJECT_TOML)
    with tomlfile.open("rb") as f:
        pinfo = tomllib.load(f)
    return pinfo


def read_options(project_path: Path) -> dict[str, t.Any]:
    """Return the build options of ``pyproject.toml``, filled with defaults.

    Raise :exc:`ValueError` for unknown options and :exc:`TypeError` for values
    of a wrong type.
    """
    tool = read_pyproject_toml(project_path).get("tool", {})
    options = tool.get("ablib", {}).get("buildpkg", {})
    for name, value in options.items():
        if name not in DEFAULT_OPTIONS:
            raise ValueError(f"Unknown buildpkg option '{name}'!")
        expected = type(DEFAULT_OPTIONS[name])
        if not isinstance(value, expected):
            raise TypeError(
                f"The buildpkg option '{name}' must be of type "
                f"{expected.__name__}!"
            )
    return DEFAULT_OPTIONS | options


@functools.cache
def read_doc_config(make_py: Path) -> types.ModuleType:
    """Return the documentation config of ``make_py``."""
    return builddoc.load_config(make_py)


# ============================================================================ #


def print_cp_op(src: Path, dst: Path, base: Path) -> None:
    """Print the ``src`` and ``dst`` paths of a copy operation.

    The paths are relative to ``base`` if possible, else printed as they are.
    """
    try:
        src_rel = src.relative_to(base)
    except ValueError:
        src_rel = src
    try:
        dst_rel = dst.relative_to(base)
    except ValueError:
        dst_rel = dst
    print(f"{src_rel} => {dst_rel}")


def copy_path(src: Path, dst: Path, clean: bool = False) -> None:
    """Copy ``src`` to ``dst``; with ``clean``, delete ``dst`` first."""
    if clean:
        remove_path(dst)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy(src, dst)


def move_path(src: Path, dst: Path, clean: bool = False) -> None:
    """Move ``src`` to ``dst``; with ``clean``, delete ``dst`` first."""
    if clean:
        remove_path(dst)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
        remove_path(src)
    else:
        shutil.move(src, dst)


def _retry_writable(
    func: t.Callable[[str], object], path: str, exc: BaseException
) -> None:
    """Remove a read-only entry, which only Windows refuses."""
    if not IS_WINNT or func not in (os.unlink, os.rmdir):
        raise exc
    Path(path).chmod(stat.S_IWRITE)
    func(path)


def remove_path(*paths: Path) -> None:
    """Remove the files or directories; missing ones are ignored.

    The target of a link is kept. Raise :exc:`OSError` if something can't be
    removed, e.g. because another program uses it.
    """
    for path in paths:
        if path.is_symlink() or path.is_junction():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path, onexc=_retry_writable)
        else:
            path.unlink(missing_ok=True)


def zip_dir(zip_fname: Path, root_dir: StrPath, clean: bool = False) -> None:
    """Zip the content of ``root_dir``; with ``clean``, delete it afterwards."""
    shutil.make_archive(
        str(zip_fname.with_suffix("")), "zip", root_dir=root_dir
    )
    if clean:
        remove_path(Path(root_dir))


@contextmanager
def perform_dist(project_path: Path) -> t.Generator[None]:
    """Run the build in the project path and clean up afterwards."""
    # We will store the current 'cwd', set the new 'cwd' to the project path,
    # and after building the distribution, we reset 'cwd' back to the original
    # one.
    cwd = Path.cwd()
    os.chdir(project_path)
    try:
        yield
    finally:
        os.chdir(cwd)

        # Do clean up. An error must not hide one of the build.
        for name in BUILD_DIRS:
            try:
                remove_path(Path(project_path, name))
            except OSError as err:
                print(f"Warning: {err}", file=sys.stderr)


# ============================================================================ #


def create_iss_duplicate(project_path: Path, iss_file_org: Path) -> Path:
    """Create an updated duplicate of the iss-file and return its path.

    The following definitions get their current values:

    .. code-block:: text

       #define MyAppVersion ""
       #define MyAppSourceDir ""
       #define MyAppInstallerMarker ""

    The iss-file must be encoded as ``utf-8-sig``.
    """
    # Subdir 'build' is fixed in 'setup_nt.py' and should not be changed.
    build_dir = Path(project_path, "build")

    # Read info from pyproject.toml.
    pinfo = read_pyproject_toml(project_path)
    regex = re.compile(
        r'^#define +(?P<key>[a-zA-Z_]\w*) +"(?P<value>[^"]*)"', flags=re.M
    )
    repl_map = {
        "MyAppVersion": pinfo["project"]["version"],
        "MyAppSourceDir": str(build_dir),
        "MyAppInstallerMarker": INSTALLER_MARKER,
    }

    def _replacer(matchobj: re.Match[str]) -> str:
        """Return the definition with its current value."""
        full = matchobj.group(0)
        key = matchobj.group("key")
        if key in repl_map:
            pos = matchobj.start(0)
            start, end = matchobj.span("value")
            full = full[: start - pos] + repl_map[key] + full[end - pos :]
        return full

    # Write out the duplicated iss-file, while replacing the definitions.
    content = iss_file_org.read_text(encoding="utf-8-sig")
    content = regex.sub(_replacer, content)
    iss_file_duplicated = None
    with tempfile.NamedTemporaryFile(
        "w+", encoding="utf-8-sig", dir=iss_file_org.parent, delete=False
    ) as fobj:
        fobj.write(content)
        iss_file_duplicated = Path(fobj.name)
    return iss_file_duplicated


# ============================================================================ #


def _run_python(*args: StrPath) -> None:
    """Run the current Python; a failure raises an error."""
    argv = [sys.executable, *args]
    sys.stdout.flush()  # keeps the order of messages in pipes and files
    subprocess.run(argv, check=True)  # noqa: S603 - the running Python


def build_source_pkg(
    project_path: Path,
    output_path: Path,
    sdist: bool = True,
    wheel: bool = True,
) -> None:
    """Build the source (sdist) and built (wheel) distributions.

    Nothing is built without ``pyproject.toml``.
    """
    names = [n for n, on in (("sdist", sdist), ("wheel", wheel)) if on]
    if not names:
        return
    print(f"Build {' and '.join(names)}...")
    tomlfile = Path(project_path, PYPROJECT_TOML)
    if not tomlfile.exists():
        print(f"No '{PYPROJECT_TOML}' found!")
        return

    # Remove the 'egg-info' folder before build, to ensure having an up-to-date
    # content when building the distributions (e.g. updated 'MANIFEST.in' rules
    # are properly considered => https://github.com/pypa/setuptools/issues/436)
    for name in Path(project_path, "src").glob("*.egg-info"):
        remove_path(name)

    with perform_dist(project_path):
        # Without a flag, the wheel is built from the sdist
        flags = [f"--{names[0]}"] if len(names) == 1 else []
        _run_python("-m", "build", "-o", output_path, *flags)


def build_installer(project_path: Path) -> None:
    """Build the Windows installer from the frozen app in :code:`build`.

    It needs ``setup.iss`` and Inno Setup; nothing is built without them.
    """
    print("Build winnt installer...")
    iss_file = Path(project_path, SETUP_ISS)
    if not iss_file.exists():
        print(f"No '{SETUP_ISS}' found!")
        return
    if not shutil.which(INNO_SETUP_EXE):
        print("Warning: Inno Setup is not on $PATH!")
        return

    iss_duplicate = create_iss_duplicate(project_path, iss_file)
    try:
        argv = [INNO_SETUP_EXE, iss_duplicate]
        sys.stdout.flush()
        subprocess.run(argv, check=True)  # noqa: S603 - Inno Setup, own script
    finally:
        iss_duplicate.unlink(missing_ok=True)


def build_winnt_pkg(
    project_path: Path,
    output_path: Path,
    zip: bool = False,
    clean_zipped_dirs: bool = False,
    *,
    winnt: bool = True,
    installer: bool = True,
    winnt_docs: bool = False,
) -> None:
    """Build the Windows executable package and the installer.

    It works on Windows only and needs ``setup_nt.py``. ``zip`` also zips the
    resulting :code:`winnt` folder, which ``clean_zipped_dirs`` then removes.
    ``winnt`` and ``installer`` select the outputs. ``winnt_docs`` adds the
    documentation to the app; it must be built already.

    Raise :exc:`FileNotFoundError` if ``winnt_docs`` finds no documentation.
    """
    if not IS_WINNT or not (winnt or installer):
        return
    print("Build winnt packages...")
    setup_nt_path = Path(project_path, SETUP_NT_PY)
    if not setup_nt_path.exists():
        print(f"No '{SETUP_NT_PY}' found!")
        return
    if winnt_docs and not Path(project_path, DOCS_MAKE_PY).exists():
        raise FileNotFoundError(f"No '{DOCS_MAKE_PY}' for the app's docs!")

    output_path.mkdir(parents=True, exist_ok=True)
    with perform_dist(project_path):
        # Subdir 'build' is fixed in 'setup_nt.py' and should not be changed.
        build_dir = Path(project_path, "build")
        installer_dir = Path(project_path, INSTALLER_DIR)
        remove_path(installer_dir)  # of an earlier, incomplete build

        # cx_Freeze >= 8.6 runs 'egg_info' itself and adds the project's
        # metadata to the frozen build.
        print("Run build...")
        _run_python(setup_nt_path, "build")

        if winnt_docs:
            print()
            copy_doc(project_path, Path(build_dir, DOCS_DIR))

        # An own 'setup_nt.py' may have built the installer already.
        if installer and not installer_dir.exists():
            print()
            build_installer(project_path)

        # Move build directory to distribution path.
        if winnt:
            print()
            print("Move winnt package to output path...")
            winnt_path = Path(output_path, "winnt")
            print_cp_op(build_dir, winnt_path, project_path)
            move_path(build_dir, winnt_path)

            # Zip winnt package.
            if zip:
                print()
                print("Zip winnt package on output path...")
                zip_fname = Path(output_path, f"{output_path.name}-winnt.zip")
                print_cp_op(winnt_path, zip_fname, project_path)
                zip_dir(zip_fname, winnt_path, clean=clean_zipped_dirs)

        # Move setup-x64-installer to distribution path if it exists.
        if installer and installer_dir.exists():
            print()
            print("Move winnt installer to output path...")
            for src in installer_dir.iterdir():
                dst = Path(output_path, src.name)
                print_cp_op(src, dst, project_path)
                move_path(src, dst)
        remove_path(installer_dir)


def build_doc(project_path: Path, fresh: bool = False) -> None:
    """Build the project documentation in auto mode.

    ``fresh`` cleans the build directory first.
    """
    print("Build documentation...")
    make_py = Path(project_path, DOCS_MAKE_PY)
    if not make_py.exists():
        print(f"No '{DOCS_MAKE_PY}' found!")
        return

    if fresh:
        builddoc.build(*(make_py, "clean"))
    builddoc.build(*(make_py, "auto"))


def clean_doc(project_path: Path) -> None:
    """Clean the build directory of the project documentation."""
    print("Clean documentation build directory...")
    make_py = Path(project_path, DOCS_MAKE_PY)
    if not make_py.exists():
        print(f"No '{DOCS_MAKE_PY}' found!")
        return

    builddoc.build(*(make_py, "clean"))


def copy_doc(
    project_path: Path,
    doc_output_path: Path,
    doc_type_pattern: str = "html*",
    zip: bool = False,
    clean_zipped_dirs: bool = False,
) -> None:
    """Copy the documentation matching the type pattern.

    ``zip`` also zips the resulting :code:`docs` folder, which
    ``clean_zipped_dirs`` then removes. Raise :exc:`FileNotFoundError` if
    nothing matches ``doc_type_pattern``.
    """
    print(f"Copy documentation based on type pattern '{doc_type_pattern}'...")
    make_py = Path(project_path, DOCS_MAKE_PY)
    if not make_py.exists():
        print(f"No '{DOCS_MAKE_PY}' found!")
        return

    doc_config = read_doc_config(make_py)
    docpath_build = Path(make_py.parent, doc_config.builddir)
    html_doc_dirs = list(Path(docpath_build).glob(doc_type_pattern))
    doc_dir_num = len(html_doc_dirs)
    if not doc_dir_num:
        raise FileNotFoundError(
            f"No documentation found by type pattern '{doc_type_pattern}' "
            f"in {docpath_build}!"
        )

    # Copy documentation to output dir.
    for src in html_doc_dirs:
        # The content of a single doc-dir is copied directly into the
        # destination, whereas multiple doc-dirs keep their separation by dirs.
        subdir = src.name if doc_dir_num > 1 else ""
        dst = Path(doc_output_path, subdir)
        print_cp_op(src, dst, project_path)
        copy_path(src, dst)

    # Zip documentation.
    if zip:
        print()
        print("Zip documentation...")
        doc_parent = doc_output_path.parent
        zip_fname = Path(doc_parent, f"{doc_parent.name}-docs.zip")
        print_cp_op(doc_output_path, zip_fname, project_path)
        zip_dir(zip_fname, doc_output_path, clean=clean_zipped_dirs)


# ============================================================================ #


def _check_output_path(
    versioned_output_path: Path, source_paths: list[Path]
) -> None:
    """Raise :exc:`ValueError` if the build would delete packages or sources.

    The first one of ``source_paths`` is the project itself.
    """
    path = versioned_output_path.resolve()
    temporary = [Path(src, name) for src in source_paths for name in BUILD_DIRS]
    own = [Path(source_paths[0], name) for name in (DOCS_DIR, INSTALLER_DIR)]
    for folder in (*temporary, *own):
        if path.is_relative_to(folder.resolve()):
            raise ValueError(f"Output path {path} must not be in {folder}!")
    for src in source_paths:
        if src.resolve().is_relative_to(path):
            raise ValueError(f"Output path {path} contains the sources {src}!")
    for name in SOURCE_MARKERS:
        if Path(path, name).exists():
            raise ValueError(
                f"Output path {path} contains '{name}', it seems to be a "
                "source directory!"
            )


def _check_doc_builddir(
    versioned_output_path: Path, project_path: Path, needs_winnt_docs: bool
) -> None:
    """Raise :exc:`ValueError` if cleaning would delete packages or the docs.

    The documentation is cleaned last. The app's docs are copied from it after
    the temporary directories are deleted.
    """
    make_py = Path(project_path, DOCS_MAKE_PY)
    if not make_py.exists():
        return
    builddir = Path(make_py.parent, read_doc_config(make_py).builddir).resolve()
    path = versioned_output_path.resolve()
    if path.is_relative_to(builddir) or builddir.is_relative_to(path):
        raise ValueError(
            f"Output path {path} and the documentation's builddir {builddir} "
            "must not contain each other!"
        )
    if needs_winnt_docs:
        for name in (*BUILD_DIRS, INSTALLER_DIR):
            folder = Path(project_path, name).resolve()
            if builddir.is_relative_to(folder):
                raise ValueError(
                    f"The documentation's builddir {builddir} must not be in "
                    f"{folder}!"
                )


def _needs_winnt_docs(options: dict[str, t.Any]) -> bool:
    """Return `True` if the Windows app gets the documentation."""
    return (
        IS_WINNT
        and options["winnt-docs"]
        and (options["winnt"] or options["installer"])
    )


def _prepare(
    project_path: Path, **arguments: str | Path | bool | None
) -> tuple[dict[str, t.Any], Path, list[Path]]:
    """Return the options, the versioned output path and the source paths.

    ``arguments`` are those of :func:`build`. Nothing is changed on disk.

    Raise :exc:`FileNotFoundError` if the project or the documentation for the
    app is missing, and :exc:`ValueError` if the project has no static name or
    version.
    """
    if not project_path.exists():
        raise FileNotFoundError(f"Project path {project_path} doesn't exist!")

    options: dict[str, t.Any] = read_options(project_path) | {
        name.replace("_", "-"): value
        for name, value in arguments.items()
        if value is not None
    }
    output_path = Path(project_path, options["output-path"]).resolve()
    if output_path == project_path:
        # Ensure output path is not the same as project path. Use the default
        # dir in this case.
        output_path = Path(project_path, OUTPUT_PATH).resolve()

    pinfo = read_pyproject_toml(project_path).get("project", {})
    for name in ("name", "version"):
        if name not in pinfo:
            raise ValueError(f"No '{name}' in [project] of {PYPROJECT_TOML}!")
    version_dir = f"{pinfo['name']}-{pinfo['version']}"
    versioned_output_path = Path(output_path, version_dir)

    source_paths = [project_path]
    dependencies = pinfo.get("dependencies", [])
    names = [canonicalize_name(Requirement(dep).name) for dep in dependencies]
    if ablib.PKGNAME in names:
        # Include 'ablib' distribution if required.
        source_paths.append(ablib.PROJDIR)

    _check_output_path(versioned_output_path, source_paths)
    if (
        _needs_winnt_docs(options)
        and Path(project_path, SETUP_NT_PY).exists()
        and not Path(project_path, DOCS_MAKE_PY).exists()
    ):
        raise FileNotFoundError(f"No '{DOCS_MAKE_PY}' for the app's docs!")
    needs_winnt_docs = _needs_winnt_docs(options)
    if options["docs"] or needs_winnt_docs:
        _check_doc_builddir(
            versioned_output_path, project_path, needs_winnt_docs
        )
    return options, versioned_output_path, source_paths


def build(
    project_path: str | Path,
    output_path: str | Path | None = None,
    *,
    docs: bool | None = None,
    sdist: bool | None = None,
    wheel: bool | None = None,
    winnt: bool | None = None,
    installer: bool | None = None,
    winnt_docs: bool | None = None,
    clean_zipped_dirs: bool | None = None,
) -> None:
    """Build the distribution collection of the project at ``project_path``.

    It goes into a versioned subdir of ``output_path``. ``docs``, ``sdist``,
    ``wheel``, ``winnt`` and ``installer`` select the outputs. ``winnt_docs``
    adds the documentation to the Windows app, even without ``docs``.
    ``clean_zipped_dirs`` removes the generated dirs after zipping them. `None`
    takes the value of :func:`read_options`.

    Raise :exc:`FileNotFoundError` if the project or the documentation for
    ``winnt_docs`` is missing, and :exc:`ValueError` if the project has no
    static name or version, or if the build would delete packages or sources at
    ``output_path``. For invalid options, see :func:`read_options`.
    """
    project_path = Path(project_path).resolve()
    options, versioned_output_path, source_paths = _prepare(
        project_path,
        output_path=output_path,
        docs=docs,
        sdist=sdist,
        wheel=wheel,
        winnt=winnt,
        installer=installer,
        winnt_docs=winnt_docs,
        clean_zipped_dirs=clean_zipped_dirs,
    )
    output_path = versioned_output_path.parent
    needs_winnt_docs = _needs_winnt_docs(options)

    print(f"Perform building packages for <{project_path}>...")
    print(f"Build the distribution collection on path <{output_path}>...")

    # Cleanup versioned output path before building packages.
    remove_path(versioned_output_path)

    # Build the documentation.
    if options["docs"] or needs_winnt_docs:
        print()
        build_doc(project_path, fresh=True)
    if options["docs"]:
        copy_doc(
            project_path,
            Path(versioned_output_path, DOCS_DIR),
            zip=True,
            clean_zipped_dirs=options["clean-zipped-dirs"],
        )

    # Build source and built distribution.
    for path in source_paths:
        print()
        build_source_pkg(
            path,
            versioned_output_path,
            sdist=options["sdist"],
            wheel=options["wheel"],
        )

    # Build windows executables (only if OS is Windows).
    print()
    build_winnt_pkg(
        project_path,
        versioned_output_path,
        zip=True,
        clean_zipped_dirs=options["clean-zipped-dirs"],
        winnt=options["winnt"],
        installer=options["installer"],
        winnt_docs=options["winnt-docs"],
    )

    # Clean the build directory of the documentation.
    if options["docs"] or needs_winnt_docs:
        print()
        clean_doc(project_path)

    print()
    print(f"Completed! Distribution collection is on path '{output_path}'.")


def _command_name(command: str | list[StrPath]) -> str:
    """Return the name of the failed command for the error message."""
    if isinstance(command, str):
        return command
    names = [part for part in command if part not in (sys.executable, "-m")]
    return Path(names[0]).name


def launch() -> None:
    """Run as command line tool."""
    parser = argparse.ArgumentParser(
        prog=Path(__file__).stem,
        description="Build the distribution collection of a project.",
        epilog="Defaults can be set in pyproject.toml: [tool.ablib.buildpkg].",
    )
    parser.add_argument(
        "project_path",
        nargs="?",
        help="project directory (default: nearest one with pyproject.toml, "
        "from the current directory upwards)",
    )
    parser.add_argument(
        "-o",
        "--output-path",
        metavar="PATH",
        help=f"relative to the project (default: {OUTPUT_PATH})",
    )
    for name, text in (
        ("docs", "output the documentation"),
        ("sdist", "output the source distribution"),
        ("wheel", "output the wheel"),
        ("winnt", "output the Windows app"),
        (
            "installer",
            "output the Windows installer (Inno Setup, needs setup.iss)",
        ),
        ("winnt-docs", "add the documentation to the Windows app"),
        ("clean-zipped-dirs", "remove the generated dirs after zipping them"),
    ):
        default = "yes" if DEFAULT_OPTIONS[name] else "no"
        parser.add_argument(
            f"--{name}",
            action=argparse.BooleanOptionalAction,
            help=f"{text} (default: {default})",
        )
    options = vars(parser.parse_args())
    project_path = options.pop("project_path")
    # Only user errors: errors of the build itself keep their traceback
    try:
        if project_path is None:
            project_path = find_project_path(Path.cwd())
        _prepare(Path(project_path).resolve(), **options)
    except (OSError, TypeError, ValueError) as err:
        parser.error(str(err))
    try:
        build(project_path, **options)
    except subprocess.CalledProcessError as err:
        name = _command_name(err.cmd)
        print(f"Error: {name} failed ({err.returncode}).", file=sys.stderr)
        sys.exit(1)


# ============================================================================ #

if __name__ == "__main__":
    launch()
