# Assorted Base Library

The package Assorted Base Library (ablib) is a library that contains various,
general base modules and tools for general use in other projects.

## Changelog

Most recent changes are listed in the [Changelog](CHANGELOG.md).

Please examine the changes before updating to a new release. Maybe there are
incompatible changes mentioned, which you should keep in mind when upgrading to
a new release.

The changelog is also included within the distribution packages.

## Installing

### Library

Just use the output packages of the [Automatized Build](#automatized-build) as usual.

## Development

Before starting development, checkout the source code from the git-repo and
create your own dev-branch. Ensure to fullfil the needed
[requirements](#requirements) to develop Assorted Base Library.

### Requirements

- Python version
  - Python >= 3.13.4
- Python package dependencies
  - Look into the included `pyproject.toml` file.

### Using uv

It is possible to use [uv](https://github.com/astral-sh/uv) when developing this
project. It is fast, save and convenient, since it includes: Automatic
environment and dependency management, Python version management, deterministic
lockfiles and more. Just clone the repo, and then directly use `uv run
[COMMAND]` for developing and testing.

**Note:** Not all of this project's workflow has been adapted to uv yet (e.g.,
building the distributions). Some parts of this README still reflect the
original pip workflow. When using uv, you're responsible for identifying and
adjusting these parts yourself and to ensure it is installed beforehand.

Sync with `uv sync --extra gui` (wxPython).

### Project metadata and versioning

All project metadata, including the version specifier, must be defined in the
[pyproject.toml](https://packaging.python.org/en/latest/specifications/pyproject-toml/)
file, located in the project root.

The project adheres to the [version scheme](https://packaging.python.org/en/latest/specifications/version-specifiers/)
used for Python software distributions. See some example below:

```
1.0.dev0
1.0a1
1.0b2
1.0rc1
1.0
1.0.post1
1.0.1
```

When releasing a new version, the version specifier must be updated in the
`pyproject.toml`, as well as in the corresponding release notes of the
`CHANGELOG.MD`.

**Note:** When you changed anything in the `pyproject.toml` and you have
installed the project in development mode, you have to perform a
re-installation.

```bash
python -m pip install --editable . --group dev
```

This ensures to have all metadata and dependencies up-to-date during
development.

### Development Mode

The development mode allows you to implement and test changes iteratively,
before cutting a release and preparing a distribution archive. For more infos
see here in the [setuptools documentation](https://setuptools.pypa.io/en/latest/userguide/development_mode.html).

Follow the steps below to ensure the development environment.

```bash
# Change the directory into the Assorted Base Library project on your client.
cd ablib

# Create a virtual python environment in subdirectory '.venv'. Use the option
# '--clear' if you want to delete the contents of the environment directory,
# before environment creation.
python -m venv [--clear] .venv

# Activate the virtual environment.
# Linux
source .venv/bin/activate
# Windows
.venv/Scripts/activate

# Install or upgrade all necessary dependencies and enable development mode.
python -m pip install --editable . --upgrade --group dev

# Now you can develop, test and run the tool as you need.
python -m ablib

# After finishing everything, deactivate the virtual environment.
deactivate
```

### Code Styling

The coding style should be in line with the following standards:

- [pep8](https://peps.python.org/pep-0008/)
- [ruff](https://pypi.org/project/ruff/)

The utility `ruff` is helping you to have well formatted python code. The
default settings for it are stored within the `pyproject.toml`. If you are in
[Development Mode](#development-mode) as described above and your current
working directory is pointing to the Assorted Base Library directory, just run:

```bash
ruff check . --fix
ruff format .

# Or both at once ...
echo "[LINT]" && ruff check . --fix; echo "[FORMAT]" && ruff format .
```

## Automatized Build

Build all distribution packages collectively and automatized in one single step.
That is the ...
- Source- and Wheel packages.

The result will be a distribution collection, which encapsulates the different
packages into a single versioned folder (named as `ablib-$VERSION`).

Before start, ensure the [version](#project-metadata-and-versioning) is
correctly specified, especially if you want to publish the distribution
collection later.

After all is prepared, run the automatized build with this command:

```bash
cd ablib
buildpkg [$OUTPUT_PATH]
```

The builder script `buildpkg` from the package `ablib`, will build the
distribution collection into the specified `OUTPUT_PATH`, which is by default
the directory `dist-pkg` of the project root.

Finally you will have it structured within the `OUTPUT_PATH` as following:
- `ablib-$VERSION`
  - `ablib-<version>-py3-none-any.whl`
  - `ablib-<version>.tar.gz`

This structure is reflecting the different distribution packages within its
distribution collection.

## Manual Build

The above approach is recommended, but you can also generate the different
distribution packages without the builder script - explicit and separated.

Before executing the commands you have to enter inside the package via the
command line.

```bash
cd ablib
```

Build Source- and Wheel packages:

```bash
python -m build
```

The source and wheel package will be generated in the directory `dist`. After it
the intermediate directory `*.egg-info` will appear inside the package.

---

In case you have any questions, feel free to contact me (Harald Hanöfner).
