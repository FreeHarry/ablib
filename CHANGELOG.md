# Changelog

All notable changes to the Assorted Base Library (ablib) will be documented in
this file.

## [Unreleased]

### Added
- Module `ui.clipboard`: clipboard access, which retries while another
  program holds the clipboard.
- Module `ui.theme`: one theme handling (colors, styled text controls, aui
  dock art) for all applications; they register their own colors with
  `add_colors`. `watch_system_theme` offers to restart, if the system theme
  was switched. `INDIC_SMART_HIGHLIGHT` moved there from `ui.stc`.
- Module `ui.restart`: offers to restart the application at a quiet moment
  (no running process or open dialog) and restarts it after the main loop.
- `ospath.restart_app` restarts the application, so that a calling shell
  waits until it is closed: in place on Linux and macOS, as a waited for child
  process on Windows.
- Module `ui.scaling`: `dlu` (dialog units), `icon_size` and
  `fit_notebook_pages`. Native wx only, no ctypes.
- `ui.checklist.CheckList`: check list with native checkboxes.
- `buildimglib` builds image libraries of SVG and PNG files with one module
  head. It provides bitmap bundles (`bundle`, `bundles`, `size`).
- Integrated from the predecessor library hhlib:
  - Package `ui.pathdialog` (from `hhPathDialog` and `hhPathCtrl`): file
    dialog with drives, special folders, own links and file operations. The
    links are created and edited in a link dialog (name and origin); an
    origin is resolved as absolute or relative path automatically. It works
    on Linux too and keeps its settings in a mapping given by the caller
    instead of the windows registry.
  - `cfgfile.load_legacy` (reads option files of `hhConfigParser`).
- `ui.statusbar.Statusbar`: optional last field with a round state indicator
  (`state`, `set_state`), placed left of the size grip; lighter default
  colours on dark themes (`default_state_colour`).
- `cfgfile` transforms `wx.Colour`.
- `logkit`: separate levels for logstream and logfile (`logstream_level`,
  `logfile_level`), `logstream_fmt` and `title` arguments, a `log_collector`
  of all messages by level with `reset_log_collector`,
  `LOGGING_IS_INITIALIZED`, `LogfileError` and `LogfileFormatter` with the
  `extra` attributes `insert_before` and `insert_after`.

### Changed
- Private methods of `txfile.Tree`, `txfile.TxfFile`, `ui.stc.Stc` and
  `ui.statusbar.Statusbar` are grouped in front of the own methods; the
  private methods of `txfile` start with `__` now.
- Dialog sizes and `ui.listctrl.Column` widths are in dialog units now.
- `ui.listctrl` accepts bitmap bundles in `SetSmallImages`.
- Default zebra color and caret line follow the system theme.
- `ui.finddialog`: more space around the find/replace pages; the text edit
  dialog follows the system font and uses icons for its toggle buttons.
- `ui.regexinfo` uses a web view: the table wraps its columns to the window
  width, readable colors on dark themes and a wider than high dialog.
- `logkit`: shorter separator lines in the logfile header.
- `logkit`: the root logger level is `NOTSET`, the handlers filter; `level`
  still sets both handlers. The logfile shows the file name and function
  instead of the path, uses ` <--> ` before them and `⮐` for newlines (also
  `\r\n` and `\r`); empty messages are left out.
- `ui.dim` uses `wx.aui` instead of `wx.lib.agw.aui`.

### Fixed
- `logkit`: `init_logging()` takes `sys.stdout` at call time, not at import.
- `ui.dim` never restores a window smaller than its minimum size.
- `ui.checkdialog` is at most half as wide as the screen.
- `ui.scrollmsgdialog`: html pages fit into the dialog and leave no focus
  frame copies when scrolling.
- The cli tool `buildimglib` failed with an `IndexError`.
- Toggle buttons of `ui.pwddialog` and `ui.finddialog` are too narrow on some
  GTK themes.
- Cut check boxes in `ui.checkdialog` on GTK (uses `ui.checklist` now).
- Text edit dialog of `ui.finddialog`: invisible caret and white space
  characters on dark themes, nearly invisible word wrap button on Linux.
- `ui.filetype.correct_invalid_icon` failed with a float icon size.
- Copying to the clipboard failed on Windows with `OleFlushClipboard`
  (`ui.scrollmsgdialog.set_clipbrd_text`), if another program accessed it.
- Unreadable selected text in styled text controls (white on yellow); they
  use the system highlight colors now, the smart highlighting is green.
- `ui.stc.Stc`: the smart highlighting appeared and disappeared on Linux only
  after scrolling; the default context menu appeared after the own one.
- `logkit` writes the logfile header again, if another program cleared or
  deleted the logfile in between.
- `etc.getimgdatastr` failed with an `AttributeError` (Python 2 leftover).
- `winnt.set_dropeffect_to_clipbrd` wrote 3 instead of 4 bytes, so
  `winnt.get_dropeffect_from_clipbrd` failed to read it.
- `ui.statusbar.Statusbar` changed the list of widths given by the caller.
- `ui.statusbar.Statusbar`: log message `SB_GETRECT` on Windows.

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
