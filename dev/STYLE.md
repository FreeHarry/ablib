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

1. Sphinx style; summary is one short sentence on the first line, after the
   opening quotes, never wrapped.
2. Prefer one line:

    ```python
    def run(args: argparse.Namespace) -> None:
        """Do the actual work."""
    ```

3. Longer docstring: blank line after the summary, then the why:

    ```python
    def init_logging(verbose: bool = False) -> None:
        """Log to stderr, or to a logfile if there is none.

        Frozen builds have no console, so the logfile is the fallback.
        """
    ```

4. Add fields when parameters or errors need explaining; only Sphinx fields,
   never `name = desc` lists:

    ```python
    def read_version(projdir: Path) -> str:
        """Return the version from ``pyproject.toml`` or the metadata.

        :param projdir: Directory that may contain ``pyproject.toml``.
        :raises LookupError: If neither source provides a version.
        """
    ```

## Comments

1. Comment the why, never the what; never restate code, signature or types.
2. Keep comments brief, sharp and explicit.

## Text

1. Comments, docstrings and messages in British English with correct
   grammar; fix errors in lines you touch. Spelling: codespell (gate).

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
3. Import `wx` at module level only in `ui/`; elsewhere only inside the
   functions that need it (`PLC0415`). Entry point imports `ui` lazily.

## Tests

1. One test per behaviour, including negative cases; fictional data only.
