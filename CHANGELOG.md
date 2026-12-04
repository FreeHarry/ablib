# Changelog

All notable changes to the Assorted Base Library (ablib) will be documented in
this file.

## [Unreleased]

### Added
- Module `ui.scaling`: `dlu` (dialog units), `icon_size` and
  `fit_notebook_pages`. Native wx only, no ctypes.
- `ui.checklist.CheckList`: check list with native checkboxes.
- `buildimglib` builds image libraries of SVG and PNG files with one module
  head. It provides bitmap bundles (`bundle`, `bundles`, `adapt`, `size`).
- `ui.scrollmsgdialog.set_stc_styles` and dark styles `STC_COLORS_DARK`.

### Changed
- Dialog sizes and `ui.listctrl.Column` widths are in dialog units now.
- `ui.listctrl` accepts bitmap bundles in `SetSmallImages`.
- Default zebra color, caret line and selection colors follow the system theme.

### Fixed
- `ui.dim` never restores a window smaller than its minimum size.
- `ui.checkdialog` is at most half as wide as the screen.
- `ui.scrollmsgdialog`: html pages fit into the dialog and leave no focus
  frame copies when scrolling.
- The cli tool `buildimglib` failed with an `IndexError`.
- Toggle buttons of `ui.pwddialog` and `ui.finddialog` are too narrow on some
  GTK themes.
- Cut check boxes in `ui.checkdialog` on GTK (uses `ui.checklist` now).

## [1.1.5] - 2026-01-15

### Changed
- Improve build process for the package and the documentation.
- Handle the version specifier and the development dependencies also within the
  `pyproject.toml` file.
- Rename `doc` to `docs`, to follow the python package guidelines.
- Adapt to Python 3.14.

### Fixed
- Minor bugfixes and stability improvements.

## [1.1.4] - 2025-11-27

### Changed
- Add two functions to `winnt` module: `get_drive_unc_map` and `unc_to_drive`.
- Move function `make_drive_logical` from module `winnt` to module `cadenv`.

## [1.1.3] - 2025-02-02

### Changed
- Add an optional `Extra` button to the ScrolledMessageDialog.
- Tiny adaptions for Python 3.13.
- Update copyright.

### Fixed
- Minor bugfixes and stability improvements.

## [1.1.2] - 2024-05-17

### Changed
- Improve build process for the package and the documentation.
- Use `ruff` linter and formatter.
- Some optimizations in consideration to new Python 3.12.
- Code refactoring.

### Fixed
- Invalid escape sequences in string literals in relation to `SyntaxWarning` in
  new Python 3.12.
- Linter warnings.
- Minor bugfixes and stability improvements.

## [1.1.1] - 2020-05-14

### Changed
- Extensive code refactoring.
- More consistent internal method and variable naming.
- Improve internal module and package documentation.

### Fixed
- Minor bugfixes

## [1.1] - 2018-12-19

### Changed
- Extensive code refactoring and improving since the first release.
- Support now Windows, Linux/UNIX, Mac OS X 

### Fixed
- Minor bugfixes

## [1.0] - 2004-01-01
Initial release.

---
The format is based on [Keep a Changelog](https://keepachangelog.com/en/)
and this project adheres to the [version scheme](https://packaging.python.org/en/latest/specifications/version-specifiers/) used for Python software distributions.
