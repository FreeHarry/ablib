# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Build controller for projects. Used to build a distribution collection (that
contains the different os-specific packages).

It is expecting the following files in the project directory:

- ``pyproject.toml``
- ``setup_nt.py`` (for creating the ms-windows executable)
- ``docs/make.py`` (the ``builddoc`` config file)

Based on these files the package building process is performed.

Run build::

    buildpkg.py PROJECT_PATH [OUTPUT_PATH]

The distribution packages are moved to the given output path, which is by
default ``dist-pkg``. They are bundled within a versioned subdir that represent
the distribution collection.

Is the module variable ``clean_zipped_dirs`` set to `True`, the original
generated dirs (winnt and docs) of the zipped packages will be cleaned
afterwards, in case zipping was performed.
"""

import functools
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import types
import typing as t
from contextlib import contextmanager
from pathlib import Path

from build import ProjectBuilder

import ablib
from ablib.tools import builddoc

HERE = Path(__file__).resolve().parent
OUTPUT_PATH = Path("dist-pkg")
IS_WINNT = os.name == "nt"

# These files must exist in the project directory.
PYPROJECT_TOML = Path("pyproject.toml")
SETUP_NT_PY = Path("setup_nt.py")
DOCS_DIR = Path("docs")
DOCS_MAKE_PY = Path(DOCS_DIR, "make.py")

# This marker depends on the setting in the file 'setup.iss' (Inno Setup
# installer script), located in the project directory. It is used to copy the
# installer to the proper sub directory below 'dist'.
INSTALLER_MARKER = "-setup-x64"

# Controls if zipped packages (winnt and docs) can be cleaned after zipping, or
# should be left next to zipped ones.
clean_zipped_dirs = False

# ============================================================================ #
# Functions to retrieve information from project files. Note, that these
# functions are memoized to fasten repeated access.


@functools.cache
def read_pyproject_toml(project_path: Path) -> dict:
    """Read and return the content of the 'pyproject.toml' as a python
    dictionary. It does not resolve any dynamics nor does it any other special
    transformation, but just read and return it via `tomllib.load`.
    """
    tomlfile = Path(project_path, PYPROJECT_TOML)
    with open(tomlfile, "rb") as f:
        pinfo = tomllib.load(f)
    return pinfo


@functools.cache
def read_doc_config(make_py: Path) -> types.ModuleType:
    """Read and return docs-config represented by the given ``make_py``."""
    return builddoc.load_config(make_py)


# ============================================================================ #


def print_cp_op(src: Path, dst: Path, base: Path) -> None:
    """Print ``src`` and ``dst`` paths of a copy operation relative to the given
    ``base`` root if possible. Otherwise the path is printed as it is.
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
    """Copy the given ``src`` to ``dst``. If ``clean`` is `True`, the
    destination path is deleted/cleaned before starting the copy-operation.
    """
    if clean:
        remove_path(dst)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy(src, dst)


def move_path(src: Path, dst: Path, clean: bool = False) -> None:
    """Move the given ``src`` to ``dst``. If ``clean`` is `True`, the
    destination path is deleted/cleaned before starting the move-operation.
    """
    if clean:
        remove_path(dst)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
        remove_path(src)
    else:
        shutil.move(src, dst)


def remove_path(*paths: Path) -> None:
    """Remove the given paths."""
    for path in paths:
        if not path.exists():
            continue
        elif path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.remove(path)


def zip_dir(zip_fname: Path, root_dir) -> None:
    """Zip given ``root_dir`` on zipfile. If the module variable
    ``clean_zipped_dirs`` is `True`, the directory is removed after archiving.
    """
    shutil.make_archive(zip_fname.with_suffix(""), "zip", root_dir=root_dir)
    if clean_zipped_dirs:
        remove_path(root_dir)


@contextmanager
def perform_dist(project_path: Path) -> t.Generator:
    """Context manager for the building operations. It also takes care of the
    correct pre-settings and post-clean-ups.
    """
    # We will store the current 'cwd', set the new 'cwd' to the project path,
    # and after building the distribution, we reset 'cwd' back to the original
    # one.
    cwd = os.getcwd()
    os.chdir(project_path)
    try:
        yield
    finally:
        os.chdir(cwd)

        # Do clean up.
        for name in ["build", "dist"]:
            remove_path(Path(project_path, name))


# ============================================================================ #


def create_iss_duplicate(project_path: Path, iss_file_org: Path) -> Path:
    """Create and return a duplicate of the original iss-file.

    It updates the following definitions while duplicating the file:

    .. code-block:: text

       #define MyAppVersion ""
       #define MyAppSourceDir ""
       #define MyAppInstallerMarker ""

    The iss-file expects to be in encoding 'utf-8-sig'.
    """
    # Subdir 'build' is fixed in 'setup_nt.py' and should not be changed.
    build_dir = Path(project_path, "build")

    # Read info from pyproject.toml.
    pinfo = read_pyproject_toml(project_path)
    regex = re.compile(
        r'^#define +(?P<key>[a-zA-Z_]\w*) +"(?P<value>[^"]+)"', flags=re.M
    )
    repl_map = {
        "MyAppVersion": pinfo["project"]["version"],
        "MyAppSourceDir": str(build_dir),
        "MyAppInstallerMarker": INSTALLER_MARKER,
    }

    def _replacer(matchobj):
        """Insert the correct value from the replace-map."""
        full = matchobj.group(0)
        key = matchobj.group("key")
        if key in repl_map:
            pos = matchobj.start(0)
            start, end = matchobj.span("value")
            full = full[: start - pos] + repl_map[key] + full[end - pos :]
        return full

    # Write out the duplicated iss-file, while replacing the definitions.
    iss_file_duplicated = None
    with tempfile.NamedTemporaryFile(
        "w+", encoding="utf-8-sig", dir=iss_file_org.parent, delete=False
    ) as fobj:
        content = iss_file_org.read_text(encoding="utf-8-sig")
        content = regex.sub(_replacer, content)
        fobj.write(content)
        iss_file_duplicated = Path(fobj.name)
    return iss_file_duplicated


# ============================================================================ #


def build_source_pkg(project_path: Path, output_path: Path) -> None:
    """Build the source distribution (``sdist``) and the built distribution
    (``wheel``).
    """
    print("Build sdist and wheel packages...")
    tomlfile = Path(project_path, PYPROJECT_TOML)
    if not tomlfile.exists():
        print("No '{}' found!".format(PYPROJECT_TOML))
        return

    # Remove the 'egg-info' folder before build, to ensure having an up-to-date
    # content when building the distributions (e.g. updated 'MANIFEST.in' rules
    # are properly considered => https://github.com/pypa/setuptools/issues/436)
    for name in Path(project_path, "src").glob("*.egg-info"):
        remove_path(name)

    with perform_dist(project_path):
        argv = [sys.executable, "-m", "build", "-o", output_path]
        proc = subprocess.run(argv)
        proc.check_returncode()


def build_winnt_pkg(
    project_path: Path, output_path: Path, zip: bool = False
) -> None:
    """Build windows executable package and the installer according given paths.
    If ``zip`` is `True`, the resulting 'winnt' folder is zipped too.
    """
    if not IS_WINNT:
        return
    print("Build winnt packages...")
    setup_nt_path = Path(project_path, SETUP_NT_PY)
    if not setup_nt_path.exists():
        print("No '{}' found!".format(SETUP_NT_PY))
        return

    with perform_dist(project_path):
        # Subdir 'build' is fixed in 'setup_nt.py' and should not be changed.
        build_dir = Path(project_path, "build")

        print("Ensure metadata is available for the builder...")
        metadata_path = Path(output_path, "metadata")
        pbuilder = ProjectBuilder(project_path, sys.executable)
        pbuilder.metadata_path(metadata_path)

        # We add the metadata folder to the PYTHONPATH, so the builder app can
        # correctly find it and can add what is needed for the package.
        env = os.environ.copy()
        env["PYTHONPATH"] = str(metadata_path) + (
            os.pathsep + env["PYTHONPATH"] if "PYTHONPATH" in env else ""
        )

        print("Run build...")
        argv = [sys.executable, setup_nt_path, "build"]
        proc = subprocess.run(argv, env=env)
        proc.check_returncode()

        # Remove the metadata path, since we just need it temporary.
        remove_path(metadata_path)

        # Move build directory to distribution path.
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
            zip_dir(zip_fname, winnt_path)

        # Move setup-x64-installer to distribution path if it exists.
        installer_dir = Path(str(build_dir) + INSTALLER_MARKER)
        if installer_dir.exists():
            print()
            print("Move winnt installer to output path...")
            for src in installer_dir.iterdir():
                dst = Path(output_path, src.name)
                print_cp_op(src, dst, project_path)
                move_path(src, dst)
            remove_path(installer_dir)


def build_doc(project_path: Path, fresh: bool = False) -> None:
    """Build project documentation according given path in auto-mode. If
    ``fresh`` is `True`, the build path is cleaned before generating the
    documentation.
    """
    print("Build documentation...")
    make_py = Path(project_path, DOCS_MAKE_PY)
    if not make_py.exists():
        print("No '{}' found!".format(DOCS_MAKE_PY))
        return

    if fresh:
        builddoc.build(*(make_py, "clean"))
    builddoc.build(*(make_py, "auto"))


def clean_doc(project_path: Path) -> None:
    """Clean the build directory of the project documentation."""
    print("Clean documentation build directory...")
    make_py = Path(project_path, DOCS_MAKE_PY)
    if not make_py.exists():
        print("No '{}' found!".format(DOCS_MAKE_PY))
        return

    builddoc.build(*(make_py, "clean"))


def copy_doc(
    project_path: Path,
    doc_output_path: Path,
    doc_type_pattern: str = "html*",
    zip: bool = False,
) -> None:
    """Copy the documentation according given paths and type pattern. If ``zip``
    is `True`, the resulting 'docs' folder is zipped too.
    """
    print(f"Copy documentation based on type pattern '{doc_type_pattern}'...")
    make_py = Path(project_path, DOCS_MAKE_PY)
    if not make_py.exists():
        print("No '{}' found!".format(DOCS_MAKE_PY))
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
        # destination, whereas multiple doc-dirs keep there separation by dirs.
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
        zip_dir(zip_fname, doc_output_path)


# ============================================================================ #


def build(
    project_path: str | Path, output_path: str | Path = OUTPUT_PATH
) -> None:
    """Build the distribution collection for project on the ``project_path``
    within a versioned subdir on the given ``output_path``.
    """
    project_path = Path(project_path).resolve()
    output_path = Path(project_path, output_path).resolve()
    if output_path == project_path:
        # Ensure output path is not the same as project path. Use the default
        # dir in this case.
        output_path = Path(project_path, OUTPUT_PATH).resolve()

    print(f"Perform building packages for <{project_path}>...")
    if not project_path.exists():
        raise FileNotFoundError(f"Project path {project_path} doesn't exist!")

    print(f"Build the distribution collection on path <{output_path}>...")
    print("Read pyproject.toml to retrieve some project info...")
    pinfo = read_pyproject_toml(project_path)
    pname = pinfo["project"]["name"]
    version = pinfo["project"]["version"]
    dependencies = pinfo["project"]["dependencies"]
    version_dir = f"{pname}-{version}"
    versioned_output_path = Path(output_path, version_dir)

    # Cleanup versioned output path before building packages.
    if not project_path.is_relative_to(versioned_output_path):
        remove_path(versioned_output_path)

    # Build the documentation.
    print()
    build_doc(project_path, fresh=True)
    copy_doc(project_path, Path(versioned_output_path, DOCS_DIR), zip=True)

    # Build source and built distribution.
    print()
    build_source_pkg(project_path, versioned_output_path)
    if "ablib" in dependencies:
        # Include 'ablib' distribution if required.
        print()
        build_source_pkg(ablib.PROJDIR, versioned_output_path)

    # Build windows executables (only if OS is Windows).
    print()
    build_winnt_pkg(project_path, versioned_output_path, zip=True)

    # Clean the build directory of the documentation.
    print()
    clean_doc(project_path)

    print()
    print(f"Completed! Distribution collection is on path '{output_path}'.")


def launch():
    """Run as cli-tool."""
    argv = sys.argv[1:]
    if not argv:
        print("Give me a project directory and an optional output path.")
    else:
        build(*argv)


# ============================================================================ #

if __name__ == "__main__":
    launch()
