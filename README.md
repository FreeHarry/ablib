# Assorted Base Library (ablib)

Shared base library for Python desktop applications and tools: logging,
configuration, paths, translation, packaging helpers and wxPython dialogs and
controls.

- Core modules work without wxPython, except `imgembed`.
- GUI parts, `imgembed` and `buildimglib` need the `gui` extra.
- Fully typed; ships a `py.typed` marker.
- Runs on Windows and Linux; `winnt` and `ui.filetype` are Windows-only.

## Requirements

- Python >= 3.13.4
- Optional: wxPython >= 4.4 (`gui` extra)

## Installation

ablib is not published on PyPI. Install a
[release](https://github.com/FreeHarry/ablib/releases) by its tag:

```bash
uv add "ablib @ git+https://github.com/FreeHarry/ablib@<tag>"
uv add "ablib[gui] @ git+https://github.com/FreeHarry/ablib@<tag>"  # with wxPython
```

Or install a built wheel with `uv add path/to/ablib-<version>-py3-none-any.whl`.

To build a project that refers to `../ablib`, clone ablib next to it.

## Documentation

The [documentation](https://freeharry.github.io/ablib/) contains guides for
images and translation in apps, and the API reference.

## Modules

<details>
<summary>Core modules (no wxPython needed)</summary>

| Module | Purpose |
|---|---|
| `etc` | General helpers; lazy gettext `_` |
| `g11n` | UI language: translation, locale, language files |
| `logkit` | Logging setup for applications |
| `cfgfile` | Option files for app settings |
| `cfgtoml` | TOML configuration with merged tables and converters |
| `ospath` | Paths, drives, special folders, trash, links |
| `winnt` | Windows-only helpers (drives, volumes, folders) |
| `echo` | Encoding-safe console output |
| `progressbar` | Progress bar for console or GUI |
| `lrtscheduler` | Threaded scheduling of long-running tasks |
| `packer` | Zip files with progress callbacks |
| `pkginfo` | Package information store |
| `cadenv` | CAD environment helpers |
| `tebistxf` | Read and write Tebis TXF (Tebis Exchange Format) files |
| `vcard` | vCard reader |
| `imgembed` | Embed images as Python source |

</details>

<details>
<summary>GUI modules (<code>gui</code> extra)</summary>

| Module | Purpose |
|---|---|
| `ui` | `top_window`, `return_code`: helpers for windows and dialogs |
| `ui.aboutdlg` | Native about dialog |
| `ui.busywin` | Busy window |
| `ui.checkdialog` | Dialog to check items of a list |
| `ui.checklist` | Check list with native checkboxes |
| `ui.choicedialog` | Dialog to choose an item of a list |
| `ui.clipboard` | Robust clipboard access, including file paths |
| `ui.console` | Console on a text control, e.g. for stdout and stderr |
| `ui.copydialog` | Copy or move files with a progress dialog |
| `ui.dim` | Save and restore window sizes, positions and perspectives |
| `ui.filetype` | File type information on Windows |
| `ui.finddialog` | Find and replace dialog |
| `ui.imglib` | Image files of a package as bitmaps and icons |
| `ui.listctrl` | Virtual report list |
| `ui.msgdialog` | Message dialog |
| `ui.pathdialog` | File dialog with drives, links and file operations |
| `ui.popupbox` | Combo-box-style popup with optional search |
| `ui.pwddialog` | Password dialog |
| `ui.regexinfo` | Regular expression help dialog and button |
| `ui.repldialog` | Replace dialog with four buttons |
| `ui.restart` | Restart the application, e.g. after a theme change |
| `ui.scaling` | Sizes relative to the system font |
| `ui.scrollmsgdialog` | Scrolled message dialog (text, editor, HTML, web view) |
| `ui.statusbar` | Status bar with an optional state button |
| `ui.stc` | Text editor based on `wx.stc` |
| `ui.theme` | Light and dark system theme and its colours |
| `ui.wxbmp` | Bitmap conversion, bitmaps of path lists, `BitmapPanel` |

</details>

## Command-line tools

These tools are meant for projects that use ablib.

<details>
<summary>Commands</summary>

| Command | Purpose |
|---|---|
| `buildpkg PROJECT_PATH [OUTPUT_PATH]` | Build docs, sdist, wheel and Windows app into `OUTPUT_PATH/<name>-<version>` (default `dist-pkg`) |
| `builddoc MAKE_PY [BUILDER] [OPTIONS]` | Build Sphinx documentation configured by a `make.py` |
| `buildimglib CONFIG` | Build an image library module from a config file |

</details>

## Development

```bash
git clone https://github.com/FreeHarry/ablib
cd ablib
uv sync --extra gui
git config core.hooksPath dev/githooks   # run the gate before each commit
```

| Task | Command |
|---|---|
| Quality gate (format, lint, docstrings, types, tests) | `uv run dev/check.py` |
| Apply format and lint fixes | `uv run dev/check.py --fix` |
| Single test | `uv run pytest tests/test_x.py::test_y` |
| Build the documentation in `docs/build/html` | `uv run --extra gui docs/make.py` |
| Bump version | `uv version --bump patch\|minor\|major` |
| Build sdist and wheel | `uv build` |

After changing texts, update every `ablib.po` in `src/ablib/locale` with Poedit
("Update from code") and save it, which also writes the `.mo` file.

Project metadata, including the version, lives only in `pyproject.toml`.
Versions follow the [Python version specifiers](https://packaging.python.org/en/latest/specifications/version-specifiers/).
Code style: [dev/STYLE.md](dev/STYLE.md); architecture: [dev/SPEC.md](dev/SPEC.md).

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Check it for incompatible changes before
upgrading.

## Licence

[MIT](LICENSE.txt) © Harald Hanöfner
