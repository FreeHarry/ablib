"""Python version of the sphinx-quickstart makefile, configured by make.py.

:code:`MAKE_PY` is the path of the configuration file, which must be named
``make.py``. Relative paths in it refer to its directory.

Build all configured builders and languages, using mode ``-b`` of
``sphinx-build``::

    builddoc MAKE_PY auto

Build with a single builder, using mode ``-M`` (make-mode)::

    builddoc MAKE_PY html
    builddoc MAKE_PY html -a -E
    builddoc MAKE_PY text
    builddoc MAKE_PY gettext
    builddoc MAKE_PY linkcheck
    builddoc MAKE_PY clean

If :code:`translations` are configured, :code:`gettext` also updates their
catalogues with ``sphinx-intl``, which must be installed.

List the available builders::

    builddoc MAKE_PY
    builddoc MAKE_PY help

Without a builder, the options go directly to ``sphinx-build``, e.g. to show its
help::

    builddoc MAKE_PY --help

For all options, see
https://www.sphinx-doc.org/en/master/man/sphinx-build.html.

The variables in ``make.py`` and their defaults::

    sourcedir = "source"
    builddir = "build"
    sphinxopts = ""      # options for sphinx-build, as text or list
    translations = []    # languages besides "en", for 'auto' and 'gettext'

    # Only for 'auto'
    builders = ["html"]
    hhc = ""             # HTML Help compiler for 'htmlhelp' on Windows
    preprocess = None    # function (lang, builder, builddir), called before
    postprocess = None   # and after each build

The environment variables :code:`SPHINXBUILD` and :code:`SPHINXINTL` replace the
commands ``sphinx-build`` and ``sphinx-intl``.
"""

import argparse
import importlib.util
import os
import shlex
import subprocess
import sys
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypedDict, Unpack

from ablib.etc import StrPath

IS_WINNT = os.name == "nt"

# Commands; environment variables can replace them.
SPHINXBUILD = Path(os.getenv("SPHINXBUILD", "sphinx-build"))
SPHINXINTL = Path(os.getenv("SPHINXINTL", "sphinx-intl"))

# Set by 'build' from the configuration
ENVIRONMENT: dict[str, str]
SOURCEDIR: Path
BUILDDIR: Path
SPHINXOPTS: list[str]

# This is the default configuration buffer. It designates all necessary
# sections and options.
DEFAULT_CONFIG = {
    # Default sphinx options
    "sourcedir": "source",
    "builddir": "build",
    "sphinxopts": "",
    # Builddoc related options; only used with builders 'gettext' and 'auto'
    "translations": [],
    # Builddoc related options; only used with builder 'auto'
    "builders": ["html"],
    "hhc": "",
    # Process-options take a function with 3 args: lang, builder, builddir
    "preprocess": None,
    "postprocess": None,
}

# ============================================================================ #


class RunOptions(TypedDict, total=False):
    """Options of :func:`run_process`, passed to :func:`subprocess.run`."""

    capture_output: bool
    text: bool


def load_config(path: StrPath) -> types.ModuleType:
    """Load the configuration from a Python file or raise :exc:`ImportError`."""
    spec = importlib.util.spec_from_file_location("builddoc_makepy", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Can't load the configuration {path}")
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)

    for name in DEFAULT_CONFIG:
        if not hasattr(config, name):
            setattr(config, name, DEFAULT_CONFIG[name])
    return config


def get_default_sphinx_env() -> dict[str, str]:
    """Return the environment for running Sphinx as subprocess."""
    env = os.environ.copy()
    bin = "Scripts" if IS_WINNT else "bin"
    # TODO: On windows `env` cannot override the PATH environment variable if
    # `shell=False`.
    env["PATH"] = str(Path(sys.exec_prefix, bin)) + os.pathsep + env["PATH"]
    return env


def get_full_builddir(builder: str, lang: str = "") -> Path:
    """Return the build dir of the builder for the language."""
    subdir = f"{builder}-{lang}" if lang not in ["", "en"] else builder
    return Path(BUILDDIR, subdir)


def run_process(
    command: Sequence[StrPath], **kwargs: Unpack[RunOptions]
) -> subprocess.CompletedProcess[Any]:
    """Run the command in a subprocess with the build environment."""
    sys.stdout.flush()  # Do flushing possible pending messages!
    # Build tools of the project's own configuration
    p = subprocess.run(command, env=ENVIRONMENT, **kwargs)  # noqa: S603
    return p


def cli_build(builder: str, languages: str = "") -> None:
    """Build in make-mode (``-M``), or pass the options without builder.

    With the builder :code:`gettext`, the translations of the comma-separated
    ``languages`` are updated, too.
    """
    command: list[str | Path] = [SPHINXBUILD]
    if builder:
        command += ["-M", builder, SOURCEDIR, BUILDDIR, *SPHINXOPTS]
    else:
        command += SPHINXOPTS
    run_process(command).check_returncode()

    # Just add translations
    if builder == "gettext" and languages:
        target = get_full_builddir(builder)
        command = [SPHINXINTL, "update", "-p", target, "-l", languages]
        run_process(command).check_returncode()


def auto_build(config: types.ModuleType) -> None:
    """Build all configured builders and languages, using the ``-b`` mode."""
    translations = ["en", *config.translations]
    for lang in translations:
        for builder in config.builders:
            builddir = get_full_builddir(builder, lang)
            print(f"Auto-build <{builddir}>")

            # Run the pre process
            if config.preprocess:
                config.preprocess(lang, builder, builddir)

            # Do building
            command = [
                SPHINXBUILD,
                "-b",
                builder,
                "-d",
                Path(BUILDDIR, "doctrees"),
                "-D",
                f"language={lang}",
                *SPHINXOPTS,
                SOURCEDIR,
                builddir,
            ]
            run_process(command).check_returncode()

            # Compile htmlhelp
            if builder == "htmlhelp" and config.hhc and IS_WINNT:
                print("Running HTML Help Workshop")
                hhps = list(builddir.glob("*.hhp"))
                if not hhps:
                    print(f"Error: No hhp-file found in {builddir}")
                else:
                    command = [config.hhc, hhps[0]]
                    p = run_process(command, capture_output=True, text=True)
                    if not p.returncode:
                        # For the HTML Help Workshop, returncode=0 is an error
                        # and returncode=1 is ok!
                        print(f"Error: {p.stdout}")
                    else:
                        print("build succeeded.")
            print()

            # Run the post process
            if config.postprocess:
                config.postprocess(lang, builder, builddir)


# ============================================================================ #


def _resolve_make_py(make_py: StrPath) -> Path:
    """Return the full path; raise :exc:`ValueError` if it's no ``make.py``."""
    path = Path(make_py).resolve()
    if not (path.name.lower() == "make.py" and path.exists()):
        raise ValueError("The first argument must be a valid make.py!")
    return path


def build(make_py: StrPath, *args: str) -> None:
    """Build the documentation as configured in ``make_py``.

    The other arguments are the builder (default :code:`help`) and options for
    sphinx-build.

    The builder :code:`auto` uses the ``-b`` mode of sphinx-build. All others
    use the ``-M`` mode (make-mode). For the differences, see
    https://www.sphinx-doc.org/en/master/man/sphinx-build.html.

    Raise :exc:`ValueError` if ``make_py`` is no existing ``make.py``, and
    :exc:`subprocess.CalledProcessError` if sphinx-build or sphinx-intl fails.
    """
    cfgpath = _resolve_make_py(make_py)
    config = load_config(cfgpath)
    global ENVIRONMENT, SOURCEDIR, BUILDDIR, SPHINXOPTS
    ENVIRONMENT = get_default_sphinx_env()
    SOURCEDIR = Path(config.sourcedir)
    BUILDDIR = Path(config.builddir)
    options = config.sphinxopts
    if isinstance(options, str):
        options = shlex.split(options)
    builder = args[0] if args else "help"
    if builder.startswith("-"):
        builder = ""
    SPHINXOPTS = [*options, *(args[1:] if builder else args)]

    cwd = Path.cwd()
    try:
        # We change the working directory to the directory of the make_py,
        # because this is the base root for relative paths defined therein.
        os.chdir(cfgpath.parent)
        if builder == "auto":
            auto_build(config)
        else:
            languages = ",".join(config.translations)
            cli_build(builder, languages)
    finally:
        # Reset original working directory.
        os.chdir(cwd)


def launch() -> None:
    """Run as command line tool."""
    parser = argparse.ArgumentParser(
        prog=Path(__file__).stem,
        description="Build the Sphinx documentation configured by a make.py.",
    )
    parser.add_argument("make_py", help="path of the make.py")
    parser.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="builder (default: help) and options for sphinx-build",
    )
    args = parser.parse_args()
    try:
        _resolve_make_py(args.make_py)
    except ValueError as err:
        parser.error(str(err))
    try:
        build(args.make_py, *args.args)
    except subprocess.CalledProcessError as err:
        # Processes of the make.py can use a shell command as text
        is_text = isinstance(err.cmd, str)
        name = err.cmd if is_text else Path(err.cmd[0]).name
        print(f"Error: {name} failed ({err.returncode}).", file=sys.stderr)
        sys.exit(1)


# ============================================================================ #

if __name__ == "__main__":
    launch()
