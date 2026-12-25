# Spec

Purpose, modules and decisions of this project. Maintained with the `spec`
skill. Max 80 lines, one line per entry.

## Purpose

- Shared base library for the author's Python desktop apps and tools.
- Core modules work without wx, except `imgembed`.
- GUI parts, `imgembed` and `buildimglib` need the `gui` extra.

## Modules

| Module | Role |
|---|---|
| `etc` | Global helpers; lazy gettext `_` imported by most modules |
| `g11n` | App UI language: translation, locale, language file; wx imported lazily |
| `logkit` | Logging setup for applications |
| `cfgfile` | Option files for app settings; legacy `hhConfigParser` |
| `cfgtoml` | TOML configuration with merged tables and converters |
| `ospath` | Path helpers, drives, special folders, trash, links |
| `winnt` | Windows-only helpers (drives, volumes, folders) |
| `echo` | Encoding-safe console printing |
| `progressbar` | Progress bar for console or GUI |
| `lrtscheduler` | Threaded scheduling of long-running tasks |
| `packer` | Zip files with progress callbacks |
| `pkginfo` | Store for package information |
| `cadenv` | CAD environment helpers |
| `tebistxf` | Read and write Tebis TXF (Tebis Exchange Format) files |
| `vcard` | vCard reader |
| `imgembed` | Embed images as Python source |
| `ui.*` | wx dialogs and controls; base: `ui` (`top_window`, `return_code`), `scaling`, `theme`, `imglib`, `clipboard`, `wxbmp` (bitmap helpers) |
| `ui.pathdialog` | File dialog: `pathdialog`, `pathctrl`, `pathlist`, `pathdata`, `linkdialog` |
| `tools.builddoc` | CLI `builddoc`: Sphinx documentation build |
| `tools.buildimglib` | CLI `buildimglib`: image module from a config file |
| `tools.buildpkg` | CLI `buildpkg`: build distribution packages |

## Data flow

- Apps import modules directly; `ablib.etc._` provides translation everywhere.
- `ui.*` builds on `ospath`, `winnt`, `ui.scaling`, `ui.theme` and `ui.wxbmp`.
- `resources/images/*.svg` → `ui.imglib.ImageLibrary` → icons of `ui.*` and apps.
- `buildimglib` → `imgembed` → generated image module of an app.
- `buildpkg` → `builddoc` → `dist-pkg/<name>-<version>/` artefacts.
- `builddoc` also runs alone to build only the documentation.

## Decisions

- wx is optional (`gui` extra); `pywin32` only on Windows.
- Translation via a gettext `_` builtin; log messages stay untranslated.
- Own texts are translated in `locale/`; used as fallback of the app's catalogue.
- SVG icons are package files, read lazily with `importlib.resources`.
- Paths are `pathlib.Path` (ruff `PTH`); `str` only for display and settings.
- Fully typed (ruff `ANN`, `ty`); ships `py.typed`.
- Not on PyPI: tags create GitHub releases; own apps use an editable `../ablib`.
- API docs come from the docstrings (`docs/`); tags deploy them to GitHub Pages.
- Supports Linux and Windows, CI runs the gate on both; macOS code is untested.
