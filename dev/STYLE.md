# Code Style

Rules ruff and ty cannot enforce. Line length 80 (ruff).

## Module

1. Order: docstring → imports → `logger` → constants → `# ====… #` →
   exceptions → code grouped by topic, defined before use.
2. No copyright or license header. Metadata lives only in `pyproject.toml`.
3. Separate sections with `# ` + 76 `=` + ` #`, then a one-line title.
4. Logger: `logger = logging.getLogger(__name__)`. Configure logging only at
   the entry point.
5. Keep `if __name__ == "__main__":` only in scripts and `__main__.py`.

## Names

1. `snake_case` for functions, methods, variables, modules.
2. `PascalCase` classes, `UPPER_CASE` constants.
3. Event handlers have no `On`/`on_` prefix: `close_window`, not `OnClose`.
4. Module names never shadow stdlib or PyPI packages.

## Classes

1. Method order: magics → nonpublic (`__name`, `_name`) → public.
2. Separate method groups with `    # ========== #`.

## Docstrings

`docinspector` checks markup, names, fields and exceptions in the gate.

1. Write reStructuredText prose with Sphinx's Python roles; no sections.
2. Describe what callers need: purpose, effects, constraints, units; never
   implementation steps, types or history.
3. Prefer one line, if name, types and summary say enough; else add prose
   that explains only what isn't clear.
4. Use fields only if most parameters need explaining and prose gets hard to
   read; then for every parameter.
5. Mention return values only if they need explaining.
6. Class docstring: what an instance is. `__init__` docstring: parameters
   and exceptions, only if they need explaining.
7. Document public constants that callers use (flags, events, settings) with
   a `#:` comment directly above; Sphinx lists no others. Use plain `#` for
   internal constants.

## Comments

1. Comment the why, never the what; never restate code, signature or types.
2. Keep comments brief, sharp and explicit.

## Text

1. Comments, docstrings and messages in British English with correct
   grammar and spelling; fix errors in lines you touch.

## Code

1. Prefer the stdlib over own helpers.
2. Raise stdlib exceptions; format errors with stdlib. A library may add one
   package base exception; its own errors inherit from it.
3. Catch broad exceptions only at the entry point; log them there.
4. Exit codes: 0 ok, 1 error, 2 usage (argparse).
5. Paths with `pathlib`.
6. Pass `encoding=` to all text I/O (`open`, `read_text`, `write_text`).
7. Use `"utf-8"`; use `"cp1252"` only for files that a legacy Windows ANSI
   tool reads or writes.

## GUI (wx)

1. Method order: magics → nonpublic (`__name`, `_name`) → wx overrides →
   event handlers → own public methods.
2. Icons: `wx.ArtProvider` or SVG. No Unicode glyphs.
3. Visible wx parts (windows, dialogs, images) only in `ui/`; import
   non-visual wx elsewhere only where needed. Entry point imports `ui`
   lazily.

## Tests

1. One test per behaviour, including negative cases; fictional data only.
