# Changelog

All notable changes to the Assorted Base Library (ablib) will be documented in
this file.

## [2.4.0] - 2027-01-01

### Added
- `ImageLibrary.bundle`, `icon_size`: `base` size, e.g. for toolbars.
- `ScrolledMessageDialog`: button to wrap long lines of texts.
- `ui.htmlinfo`: dialog and button for own html info pages.
- `ui.is_reachable`: checks if a window could be dragged at a saved position.
- `Stc`: `calculate`, `walk_numbers`; `CalcDlg` steps through the numbers.
- `echo.wrap_stdout`: text after `\r` replaces the whole line in terminals.
- Docs: UI screenshots, explained flags, more detailed guides for apps.

### Changed
- `builddist`: `docs-scripts`, a list of commands, replaces `docs-script`.
- `cfgfile`: option files have the same header lines as those of `cfgtoml`.
- Frozen apps: pack `resources/**` of `ablib`, which now has html files, too.
- Regex info: sharp icon, compact table; link opens in the default browser.
- `CalcDlg`: a help window shows the operators as a table with examples.
- `Stc.modify_digits`: the dialog isn't modal and accepts only arithmetic.
- `echo.iecho`: writes text and end at once, so consoles are faster.

### Removed
- `ui.regexinfo`: use `HtmlInfoButton` with `finddialog.RegexInfoDialog`.

### Fixed
- `CopyDialog`: a failed or stopped copy keeps the old file.
- `get_dock_art`: captions aren't scaled twice on Windows.
- Disabled images have the size of the enabled ones at any display scale.
- `Stc`: the line number margin fits after a zoom or font change.
- `watch_system_theme`: no message if the used theme is active again.
- `set_stc_colors`: adapts lower-case colours to dark themes, too.
- `Stc`, path dialog: bookmark margin and icons follow display scale and font.
- Find dialog and `CalcDlg`: reopen with a reachable title bar.
- `Stc.modify_digits`: calculates "01" to "02"; no sign in "12-3".
- `RedirectTextOut`: handles `\r` and `flush` like a terminal.
- `RedirectTextOut`: threads and the exit don't hang after the main loop.
- `RedirectTextOut`: `thread_save` also allows writing in the GUI thread.
- Find dialog: its width doesn't grow with long search texts any more.
- `PathDialog`: keeps its position and size if it is slightly off-screen.
- `VListCtrl.get_item_attr`: never returns the attribute of another font.
- `ScrolledMessageDialog`: no black areas in the STC view on dark GTK themes.

## [2.3.0] - 2026-12-31

### Added
- `builddist`: builds docs, sdist, wheel, Windows app and installer.

### Changed
- Docs: state that ablib is mainly for the author's own apps and tools.
- Build backend is `uv_build`; ablib's packages omit `.env` and `*.pem`.
- `ablib`: a missing version raises `LookupError`, not `AttributeError`.

### Removed
- `buildpkg` and `builddoc`; dependencies `build` and `setuptools`.
- `pkginfo`: `find_pkg_data_files` and `find_pkg_data_files2`.
- `ablib`: `PKG_INFO`, `BUILD` and path constants, except `PROJDIR`.
- `extra/launcher.bat`.

## [2.2.2] - 2026-12-30

### Removed
- Dependency `wheel`; ablib doesn't use it.

### Fixed
- `ImageLibrary`: `FileNotFoundError` for missing images in zipped packages.
- `buildpkg`: adds ablib for any spelling of its name in the dependencies.
- `buildpkg`: rejects output paths that overlap the `builddir` of the docs.
- `buildpkg`: stops if old output can't be deleted; links are removed.
- `buildpkg`: leaves no temporary file if `setup.iss` is not UTF-8.
- `builddoc`: names a failed shell command of the `make.py` in full.

## [2.2.1] - 2026-12-26

### Fixed
- `buildpkg`, `builddoc`, `buildimglib`: command name in `--help` on Windows.

## [2.2.0] - 2026-12-26

### Added
- `buildpkg`: a switch for each output, e.g. `--no-docs`, `--no-installer`.
- `buildpkg`: switches `--winnt-docs` and `--clean-zipped-dirs`.
- `buildpkg`: builds the Windows installer, if there is a `setup.iss`.
- `buildpkg`: defaults per project in `[tool.ablib.buildpkg]`.
- `ImageLibrary.refresh()` reads the image files again.

### Changed
- `ImageLibrary`: glob `pattern` replaces `recursive`; default is `*.svg`.
- `buildpkg`: finds the project upwards; output path is now `--output-path`.
- `buildpkg`, `builddoc`, `buildimglib`: own `--help`, short error messages.

### Removed
- `buildpkg.clean_zipped_dirs`; now an argument of `build`.

### Fixed
- Docs: `imgembed` and `buildimglib` work without the `gui` extra.
- `VListCtrl.select_item_from_point`: error below the last item on Linux.
- `buildpkg`: rejects output paths where it would delete packages or sources.

## [2.1.0] - 2026-12-25

### Added
- `ui.imglib.ImageLibrary`: loads images of any package, also in subfolders.

### Changed
- Own icons are package files; frozen apps must include them (see docs).

### Removed
- `ui.imglib`: functions and `catalog` of the module; use `ImageLibrary`.

## [2.0.0] - 2026-12-24

### Added
- `SourceNameScanner(obj_arg_name=...)` finds image names by keyword argument.
- `ui.return_code`: dialog return code for a button or close event.
- Own translations: de, es, fr, hu, it, nl, pl, pt_PT, ru, tr; app texts win.
- `PathDialog`: resizable sidebar; its width is kept in `config`.
- `ospath.Info(follow_links=True)` treats links like their targets.
- Documentation with API reference: https://freeharry.github.io/ablib/.

### Changed
- `txfile` renamed to `tebistxf` (Tebis Exchange Format).
- macOS is not supported for now; its code stays, but is untested.
- `cfgfile` and `lrtscheduler` import wx lazily; they work without `gui` extra.
- `ui.clipboard` imports `winnt` lazily; only file paths need `pywin32`.
- `cfgfile`: saving option names that can't be loaded raises `OptionError`.
- `packer.ZipFile`: `compr_level` applies to the archive, not the process.
- `buildpkg`, `builddoc`, `buildimglib`: usage errors on stderr, exit code 2.
- `ui.checkdialog.CheckDialog`: `size` is in dialog units.
- `VListCtrl.ensure_selection_visible`: keyword `ontop` renamed to `at_top`.
- `img.embed` moved to `imgembed`, `img.wxbmp` to `ui.wxbmp`; `img` is gone.
- `imgembed`: generated image modules pass ruff and ty without suppressions.
- `ui.finddialog.FindData`: every instance has its own history.
- `builddoc`: stops with an error if sphinx-build or sphinx-intl fails.
- `SourceNameScanner`: parameter `exclude` moved last, after `obj_arg_name`.
- `PathDialog`, `PathEvent`, `CheckList`: methods renamed to snake_case.
- `PathDialog`: arguments renamed to `default_dir` and `default_file`.
- `ProcessBreak`, `TaskInterruption`: renamed with an `Error` suffix.
- `tebistxf.DifferentClosePartTypes`: renamed with an `Error` suffix.
- Event types `myEVT_*` renamed to `EVT_TYPE_*`; the binders keep their names.
- `Stc.expand_fold`: argument `doExpand` renamed to `do_expand`.
- `FindEvent`: argument `evtType` renamed to `evt_type`.
- `RotatingFileHandlerWithHeader`: arguments `max_bytes` and `backup_count`.
- `PathInfo.iId` renamed to `icon_id`.
- `tebistxf.BaseData.iterate`: argument `path` renamed to `prefix`.
- `PathListCtrl`: own sorting (`sort_list_items`) without `ColumnSorterMixin`.
- `ui.filetype`: a missing icon file raises `IconPathError`.

### Fixed
- `SourceNameScanner`: nested calls not cut short; strings in source order.
- `ospath.site_config_dir`: no stray apostrophe in the macOS path.
- `winnt.get_drive_unc_map(swap=True)`: the first drive of a share wins.
- `etc.decode_number`: respects `negative_number_sign`.
- `tebistxf.Tree.rename_parts`: works with a `path`; `KeyError` if it's missing.
- `Statusbar.fit_fields`: no clipped texts; fields with a child don't grow.
- `Dimension`: close event bound once; windows close after `remove_dim`, too.
- `Dimension`: cleaning a pane's last AUI attribute cut the next pane.
- `Dimension`: visibility ratios outside 0 to 99 are rejected.
- `GuiBar`: the gauge value stays in its range at the end and on `reset`.
- `Bar.reset`: the current value is no longer added twice.
- `Stc.modify_digits`: counting (`=5;2`), rectangles and `**` of negatives.
- `Stc.move_lines_up`: the last line gets its line end.
- `Stc.comment_block`: caret at the line start; `Stc.is_word`: umlauts.
- `Stc.fold_all`: nested closed folds stay closed when expanding.
- `RedirectTextOut`: threads don't hang if the console is destroyed.
- `ui.copydialog`: never deletes a source that is linked as destination.
- `ui.copydialog`: an unreadable source no longer deletes the old file.
- `ui.copydialog`: "No to all" copies missing files; right texts, also `&`.
- `ui.copydialog`: links to folders are copied and moved as links.
- `ui.finddialog`: searching backwards; Cancel's result; whole words by regex.
- Dialogs without parent end modally; closing them returns `wx.ID_CANCEL`.
- `ui.scrollmsgdialog`: read-only STC shows new messages; save errors shown.
- `ui.scrollmsgdialog`: scrolling a web view froze the dialog on Windows.
- `ui.aboutdlg`: braces in the description; huge build times.
- `ui.busywin`: no errors if the window is destroyed before its timeout.
- `ui.filetype`: cached icons depend on their size; bitmaps in default size.
- `ui.pathdialog`: blanks in filters; file name after a change of the dir.
- `ui.pathdialog`: endless messages for an unreadable dir; `&` in dir names.
- `ui.pathdialog`: renaming to a name with a slash no longer moves the file.
- `VListCtrl.enable_grid_style`: works if only one kind of line is set.
- `etc`: `bracespan` with stray closing braces.
- `etc.splitcsv`: regex characters; doubled quotes in quoted fields.
- `pkginfo.Date`: arithmetic, `today()` and pickling work.
- `echo`: `join` waits for the output; no error without stdout.
- `cfgfile`: one invalid value no longer stops loading; atomic saving.
- `CfgFile`: changed options no longer change the default values.
- `cfgtoml`: nested tables with overwrite prefix; `ConfigError` if not utf-8.
- `g11n.get_languages_from_file`: ignores files that aren't utf-8.
- `logkit`: lines written to stderr in parts stay one line; flushes stderr.
- `ospath`: drives with escaped characters; no config dir moved into itself.
- `winnt`: endless `get_child_pids`; missing special folders are left out.
- `tebistxf`: updated children keep their place, new ones come last; renaming.
- `packer.IOAgent`: attributes before opening raise `AttributeError`.
- `ospath` filters, `ui.checkdialog`, `ui.popupbox`: brackets are literal.
- `vcard`: escaped characters; encodings are no longer listed as types.
- `vcard`: binary properties, `ENCODING=B`, BOMs, groups; missing line ends.
- `imgembed`: images of subdirs from zip files land in the same subdirs.
- `imglib.add`: a replaced image is shown; rebuild own image libraries.
- `imgembed`: images on another drive than the root; dirs matching a pattern.
- `builddoc`: `sphinxopts` as string; order of options without a builder.
- `buildpkg`: finds versioned `ablib` dependencies; works without any.
- `cadenv`: trailing blanks in Tebis paths; `TebisConfig` without defaults.
- Source package excludes `dev/`, `CLAUDE.md` and `TODO.md`.

### Removed
- `buildpkg.HERE`; it was unused.
- `packer.fnform`; use `ospath.fnform`.
- `txfile.USE_CACHE`; the cache was off and failed on Linux.

## [1.2.0] - 2026-12-19

### Added
- Type hints for the whole API and a `py.typed` marker for type checkers.
- `etc.WIN_ENCODING` and `etc.read_text_compat` (utf-8, cp1252 fallback).
- `ui.theme`: colors (`add_colors`), styled text, aui art, `watch_system_theme`.
- `ui.restart`: restarts the application at a quiet moment.
- `ui.top_window`: the running application's top window, typed.
- `ospath.restart_app`: restarts the application, a calling shell keeps waiting.
- `ui.scaling`: `dlu`, `icon_size`, `fit_notebook_pages`, `SizeSpec`.
- `ui.checklist.CheckList`: check list with native checkboxes.
- `ui.clipboard`: retries a busy clipboard; file paths and cut state.
- `ui.pathdialog` (from hhlib): file dialog with drives, links, file operations.
- `cfgfile.load_legacy` reads `hhConfigParser` files; transforms `wx.Colour`.
- `cfgtoml` (from testdonkey): TOML config with merged or replaced tables.
- `img.wxbmp`: bitmap conversion, bitmaps of path lists, `BitmapPanel`.
- `ui.statusbar.Statusbar`: optional state indicator (`state`, `set_state`).
- `logkit`: level, format and title options, `log_collector`, `LogfileError`.
- `ospath`: drives, special folders, links, trash, `open_in_file_manager`.
- `winnt`: drives, volume names, special folders, link targets.
- `etc.ProcessBreak` breaks `packer` and `ui.copydialog` processes.
- `txfile`: tool db template from the local Tebis installation or a path.

### Changed
- `txfile.TxfFile.write`: `extra_db` is `tool_db`, the tool db template.
- `ui.aboutdlg`: support email line only if `author_email` is given.
- `g11n` imports wx lazily; translation works without the `gui` extra.
- `ui.listctrl.VListCtrl.OnGetItem*`: parameters named as in wx.
- `buildimglib` is `img.embed`, with bitmap bundles and `SourceNameScanner`.
- `pkginfo.Version` uses `packaging` (new dependency); `is_*release` names.
- `etc.lfunc`: calling kwargs win over bound ones (like `rfunc`).
- `ospath` path patterns: only `*` and `?` are wildcards; brackets are literal.
- `ui.pathdialog.oslayer` split into `ospath`, `winnt`, `ui.clipboard`, `img`.
- `INDIC_SMART_HIGHLIGHT` moved from `ui.stc` to `ui.theme`.
- `ui.dim` uses `wx.aui` instead of `wx.lib.agw.aui`.
- Dialog sizes and `ui.listctrl.Column` widths are in dialog units.
- `ui.listctrl`: `SetSmallImages` accepts bitmap bundles.
- Default zebra color and caret line follow the system theme.
- `ui.finddialog`: roomier pages; edit dialog with system font, icon toggles.
- `ui.regexinfo`: web view with wrapping columns and dark theme colors.
- `logkit`: handlers filter; logfile shows file and function, `⮐` newlines.
- `cfgfile` option and transform errors derive from `ConfigFileError`.
- Private methods of `txfile`, `ui.stc.Stc`, `ui.statusbar` grouped first.
- `buildpkg`: winnt build needs cx_Freeze ≥ 8.6; no temporary `metadata` dir.
- Dependencies need their current versions (e.g. `wxpython>=4.4.0`).
- Paths are `pathlib.Path` in and out; display helpers and settings stay `str`.
- `ospath.splitdir`: `None` tail on no match; `fnform` matches whole dir names.
- `winnt`: drive roots like `C:\`; `get_link_target` gives `None` on errors.
- `ui.pathdialog` link origins expand environment variables.
- `cadenv`: Tebis files without BOM are cp1252, not the platform default.

### Fixed
- `ui.pwddialog.PwdField` started at the toggle button's size.
- Untranslated texts in `ui.stc` menu and digits dialog, `ospath.trash` errors.
- `ui.stc.Stc`: late smart highlighting on Linux; extra default context menu.
- Styled text controls: unreadable selection; they use system highlight colors.
- `logkit`: `init_logging()` takes `sys.stdout` at call time, not at import.
- `logkit` rewrites the logfile header after another program cleared the file.
- `ui.dim` restored windows below their minimum size.
- `ui.checkdialog`: wider than half the screen; cut check boxes on GTK.
- `ui.scrollmsgdialog`: html pages didn't fit; focus frame copies on scrolling.
- `ui.scrollmsgdialog.set_clipbrd_text` failed on a busy Windows clipboard.
- Too narrow toggle buttons in `ui.pwddialog` and `ui.finddialog` on GTK.
- `ui.finddialog` edit dialog: invisible caret, white space, word wrap button.
- Tool `buildimglib` failed with an `IndexError`.
- `getimgdatastr` failed with an `AttributeError` and for lists of files.
- `ui.filetype.correct_invalid_icon` failed with a float icon size.
- `winnt.set_dropeffect_to_clipbrd` wrote 3 instead of 4 bytes.
- `ui.statusbar.Statusbar` changed the caller's widths; logged `SB_GETRECT`.
- `ospath.Filter` didn't raise on mixed pattern types.
- `ui.msgdialog.MsgDlg` showed no icon for a `wx.Bitmap`.
- `ui.pathdialog` on Windows: `C:` opened the drive's current dir, not its root.
- `cfgfile.getwritabledir` accepted a file as writable dir.
- `ui.pathdialog.pathctrl`: relative paths showed as absolute ones below `/`.
- `ui.copydialog` failed to move files to another file system or share.
- `echo.iecho(flush=True)` raised an `AttributeError`.
- `vcard.Vcard.get_address_str` failed for addresses read from files.
- `img.embed.SourceNameScanner` failed on bytes names with an exclusion.
- `packer.ZipFile.zip` swallowed file errors and raised `UnboundLocalError`.
- `ospath.trimname` raised `UnboundLocalError`, not `ValueError`, on bad sides.
- `ui.popupbox.ListBox` failed on closing and on early `get_string_selection`.
- `ui.dim.load_dim(fit_if_not_exist=True)` failed for an `aui.AuiManager`.
- `ui.listctrl.VListCtrl.OnGetItemImage` returned `None` instead of `-1`.
- `ui.scrollmsgdialog` STC view: the font missed the default style.

### Removed
- `cfgparse` (use `cfgtoml`).
- `etc.getimgdatastr` (use `img.embed.getimgdatastr`).
- `txfile`: the embedded Tebis tool db and its functions.
- `cfgfile._test_options` and `ui.console.TestDialog` (moved into the tests).
- `ospath.samepath` and `ospath.trim_end` (use `pathlib.Path`).
- `pkginfo.Version.version_tuple`.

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
