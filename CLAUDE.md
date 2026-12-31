# CLAUDE.md

@dev/STYLE.md
@dev/SPEC.md

## Commands

- Setup: `uv sync --extra gui`
- Gate: `uv run dev/scripts/check.py` (`--fix` applies format/lint fixes)
- Single test: `uv run pytest tests/test_x.py::test_y`
- Build: `uv build`
- Bump: `uv version --bump patch|minor|major`

## Rules

1. The gate must pass before you report done.
2. Metadata (name, version, author, license) only in `pyproject.toml`.
3. Constants and config defaults defined once; import them, never copy.
4. Dependencies only via `uv add`; ask first.
5. New behaviour needs a test; `hypothesis` for pure functions with input
   ranges.
6. Module boundaries changed → update `dev/SPEC.md`.
7. Never weaken the gate: no lower coverage, no new global or per-file
   ignores. `noqa` only if no clean fix exists: specific code, reason in
   a comment, named in your report.
8. User-visible change → one line under `[Unreleased]` in `CHANGELOG.md`
   (Keep a Changelog 1.1.0 sections), max 80 chars, never wrapped; extend
   a similar entry by condensing it, never by growing it. Add the
   `[Unreleased]` heading with its first entry; never leave it empty.
