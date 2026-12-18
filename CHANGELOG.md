# Changelog

All notable changes to the Assorted Base Library (ablib) will be documented in
this file.

## [Unreleased]

### Added
- Type hints for the whole API and a `py.typed` marker for type checkers.
- `ui.theme`: shared colors, styled text and aui dock art; apps add colors via
  `add_colors`; `watch_system_theme` offers a restart on a theme switch.
- `ui.restart`: restarts the application at a quiet moment.
- `ui.top_window`: the running application's top window, typed.
- `ospath.restart_app`: restarts the application, a calling shell keeps waiting.
- `ui.scaling`: `dlu`, `icon_size`, `fit_notebook_pages` (native wx);
  `SizeSpec` and `size_tuple` for sizes as `wx.Size` or tuple.
- `ui.checklist.CheckList`: check list with native checkboxes.
- `ui.clipboard`: access retrying while another program holds the clipboard;
  file paths (`get_paths`, `set_paths`, `is_cut`, `reset_cut`).
- `ui.pathdialog` (from hhlib): file dialog with drives, special folders, links
  and file operations; runs on Linux; settings in a mapping of the caller.
- `cfgfile.load_legacy` reads `hhConfigParser` files; `cfgfile` transforms
  `wx.Colour`.
- `cfgtoml` (from testdonkey): TOML configuration with merged tables,
  `!`-prefixed tables replaced as a unit, source file per value, converters.
- `img.wxbmp`: bitmap conversion, bitmaps of path lists, `BitmapPanel`.
- `ui.statusbar.Statusbar`: optional state indicator (`state`, `set_state`).
- `logkit`: `logstream_level`, `logfile_level`, `logstream_fmt`, `title`,
  `log_collector`, `LOGGING_IS_INITIALIZED`, `LogfileError`, `LogfileFormatter`.
- `ospath`: drives, special folders, Windows links, `open_in_file_manager`,
  `can_trash`, `trash`, `get_optimize_filterstr`, `IS_WIN32`, `SIZE_UNITS`;
  `startfile` takes `open_with_fallback`.
- `winnt`: `get_drives`, `get_volume_name`, `get_special_folders`,
  `get_link_target`.
- `etc.ProcessBreak` breaks `packer` and `ui.copydialog` processes.
- `txfile`: tool db template from the local Tebis installation or a path.

### Changed
- `txfile.TxfFile.write`: `extra_db` is `tool_db`, the tool db template.
- `ui.aboutdlg`: support email line only if `author_email` is given.
- `g11n` imports wx only in the functions that need it; the translation and
  language-file helpers work without the `gui` extra.
- `ui.listctrl.VListCtrl.OnGetItem*`: parameters named as in wx (`item`,
  `column`).
- `buildimglib` is `img.embed`: one module head, bitmap bundles (`bundle`,
  `bundles`, `size`), parse filter renamed to `SourceNameScanner`.
- `pkginfo.Version` and `InvalidVersion` come from `packaging` (new dependency):
  `is_pre`/`is_post`/`is_dev` → `is_*release`, `version_tuple` removed.
- `etc.lfunc`: calling kwargs win over bound ones (like `rfunc`).
- `ospath`: brackets in path patterns match literally; only `*` and `?` are
  wildcards.
- `ui.pathdialog.oslayer` split into `ospath`, `winnt`, `ui.clipboard` and
  `img.wxbmp`.
- `INDIC_SMART_HIGHLIGHT` moved from `ui.stc` to `ui.theme`.
- `ui.dim` uses `wx.aui` instead of `wx.lib.agw.aui`.
- Dialog sizes and `ui.listctrl.Column` widths are in dialog units.
- `ui.listctrl`: `SetSmallImages` accepts bitmap bundles.
- Default zebra color and caret line follow the system theme.
- `ui.finddialog`: more space around the pages; text edit dialog uses the system
  font and icon toggle buttons.
- `ui.regexinfo`: web view with wrapping columns and dark theme colors.
- `logkit`: handlers filter, root logger at `NOTSET`; logfile shows file name
  and function, `⮐` for newlines, skips empty messages, shorter separators.
- `cfgfile`: `OptionError`, `TransformError`, `TransformTableError` derive from
  `ConfigFileError`.
- Private methods of `txfile`, `ui.stc.Stc` and `ui.statusbar.Statusbar`
  grouped first; those of `txfile` start with `__`.
- `buildpkg`: the winnt build needs cx_Freeze ≥ 8.6, which adds the project
  metadata itself; no temporary `metadata` folder on `PYTHONPATH`.
- Dependencies need at least their current versions (e.g. `setuptools>=84.2.1`,
  `wxpython>=4.4.0`).
- Paths are `pathlib.Path`: path functions and attributes of `ospath`,
  `winnt`, `cfgfile`, `cadenv`, `txfile`, `pkginfo`, `ui.clipboard`,
  `ui.copydialog` and `ui.pathdialog` return them and take `str` or `PathLike`;
  display helpers (`trimpath`, `trimname`, `strip_link_ext`, sizes) and stored
  settings stay `str`.
- `ospath.splitdir` returns `None` as tail if nothing matches; `fnform` with a
  path as mode matches whole dir names; empty roots and patterns are skipped.
- `winnt.get_drives` returns roots like `C:\`; `get_link_target` returns
  `None` on errors; `Link.save` raises `ValueError` without a filename.
- `ui.pathdialog` link origins expand environment variables.

### Fixed
- `ui.pwddialog.PwdField`: started at the toggle button's size; it starts at
  the given `size` or its best size.
- Untranslated texts in the `ui.stc` context menu and digits dialog and in
  `ospath.trash` errors.
- `ui.stc.Stc`: smart highlighting showed only after scrolling on Linux; the
  default context menu appeared after the own one.
- Styled text controls: unreadable selection (white on yellow); they use the
  system highlight colors, smart highlighting is green.
- `logkit`: `init_logging()` takes `sys.stdout` at call time, not at import.
- `logkit` rewrites the logfile header after another program cleared the file.
- `ui.dim` restored windows below their minimum size.
- `ui.checkdialog`: wider than half the screen; cut check boxes on GTK.
- `ui.scrollmsgdialog`: html pages didn't fit; focus frame copies on scrolling.
- `ui.scrollmsgdialog.set_clipbrd_text` failed on Windows while another program
  accessed the clipboard.
- Too narrow toggle buttons in `ui.pwddialog` and `ui.finddialog` on GTK.
- `ui.finddialog` text edit dialog: invisible caret and white space on dark
  themes; nearly invisible word wrap button on Linux.
- Tool `buildimglib` failed with an `IndexError`.
- `getimgdatastr` failed with an `AttributeError` and for lists of files.
- `ui.filetype.correct_invalid_icon` failed with a float icon size.
- `winnt.set_dropeffect_to_clipbrd` wrote 3 instead of 4 bytes.
- `ui.statusbar.Statusbar` changed the caller's widths; logged `SB_GETRECT` on
  Windows.
- `ospath.Filter` didn't raise on mixed pattern types.
- `ui.msgdialog.MsgDlg` showed no icon for a `wx.Bitmap`.
- `ui.pathdialog` on Windows: `C:` opened the drive's current dir, not its root.
- `cfgfile.getwritabledir` accepted a file as writable dir.
- `ui.pathdialog.pathctrl`: relative paths showed as absolute ones below `/`.
- `ui.copydialog` failed to move files to another file system or share.
- `echo.iecho(flush=True)` raised an `AttributeError`.
- `vcard.Vcard.get_address_str` failed for addresses read from files; it
  joins their non-empty parts with spaces.
- `img.embed.SourceNameScanner` failed on bytes names with an exclusion.
- `packer.ZipFile.zip` swallowed file errors and raised `UnboundLocalError`.
- `ospath.trimname` raised `UnboundLocalError` for an invalid side; now
  `ValueError`.
- `ui.popupbox.ListBox`: closing the modal box failed; `get_string_selection`
  failed before any selection.
- `ui.dim.load_dim(fit_if_not_exist=True)` failed for an `aui.AuiManager`.
- `ui.listctrl.VListCtrl.OnGetItemImage` returned `None` instead of `-1`
  without state images.
- `ui.scrollmsgdialog` STC view: the font missed the default style; no more
  deprecated `GetStyleBitsNeeded`.

### Removed
- `cfgparse` (use `cfgtoml`).
- `etc.getimgdatastr` (use `img.embed.getimgdatastr`).
- `txfile`: the embedded Tebis tool db and its functions.
- `cfgfile._test_options` and `ui.console.TestDialog` (moved into the tests).
- `ospath.samepath` and `ospath.trim_end` (use `pathlib.Path`).

## [1.1.5] - 2026-01-15

### Changed
- Improved build of the package and the documentation.
- Version specifier and development dependencies in `pyproject.toml`.
- Renamed `doc` to `docs` (Python package guidelines).
- Adapted to Python 3.14.

### Fixed
- Minor bugfixes and stability improvements.

## [1.1.4] - 2025-11-27

### Added
- `winnt`: `get_drive_unc_map` and `unc_to_drive`.

### Changed
- `make_drive_logical` moved from `winnt` to `cadenv`.

## [1.1.3] - 2025-02-02

### Changed
- Optional `Extra` button in the ScrolledMessageDialog.
- Adapted to Python 3.13.
- Updated copyright.

### Fixed
- Minor bugfixes and stability improvements.

## [1.1.2] - 2024-05-17

### Changed
- Improved build of the package and the documentation.
- `ruff` as linter and formatter.
- Adapted to Python 3.12; code refactoring.

### Fixed
- Invalid escape sequences in string literals (`SyntaxWarning` in Python 3.12).
- Linter warnings.
- Minor bugfixes and stability improvements.

## [1.1.1] - 2020-05-14

### Changed
- Extensive code refactoring; consistent internal naming.
- Improved module and package documentation.

### Fixed
- Minor bugfixes.

## [1.1] - 2018-12-19

### Changed
- Extensive code refactoring since the first release.
- Supports Windows, Linux/UNIX and Mac OS X.

### Fixed
- Minor bugfixes.

## [1.0] - 2004-01-01
Initial release.

---
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow the
[Python version specifiers](https://packaging.python.org/en/latest/specifications/version-specifiers/).
