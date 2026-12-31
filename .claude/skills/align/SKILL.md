---
name: align
description: >-
  Align this repo to the reference project (sampleproject) - compare, ask few
  grouped decisions, apply. Use when the user asks to align, sync or update a
  project to the reference or template.
argument-hint: "[path|git-url]"
---

# Align

Argument: `<ref>`, path or git URL of the reference. Missing → latest release
of `https://github.com/FreeHarry/sampleproject`:

- Tag: `gh release view -R FreeHarry/sampleproject --json tagName`; if that
  fails, `tag_name` from
  `curl -fsS https://api.github.com/repos/FreeHarry/sampleproject/releases/latest`.
- `git clone --depth 1 --branch <tag> <url>` into the scratchpad.
- No tag or clone → ask; never use `main` instead.

URL → clone it into the scratchpad. Never commit; never touch `<ref>`.

0. If `<ref>/.claude/skills/align/SKILL.md` differs from this file, follow
   that one instead.

## Manifest

- Copy: `dev/STYLE.md`, `dev/scripts/check.py`, `dev/hooks/`, `dev/githooks/`,
  `.claude/settings.json`, `.claude/skills/{align,handoff,release,spec}/`.
- Optional, GitHub releases: `.github/workflows/release.yml` (needs `ci.yml`),
  `dev/scripts/release_notes.py`.
- Optional, GitHub CI: `.github/workflows/nightly.yml`; adapt `ci.yml`: keep
  the target's systems, setup steps and extra jobs.
- Merge: `CLAUDE.md` (Commands, Rules; keep the target's build command and own
  sections), `pyproject.toml` (`[tool.*]`, groups `lint` and `test`; coverage
  `source` = own package; keep tables that `<ref>` lacks), `.gitignore` entries,
  `.python-version`, `CHANGELOG.md` format (an empty `[Unreleased]` section
  differs: delete it).
- Never copy or merge from `<ref>`: `src/`, other `tests/`, `[project]`,
  README and TODO content.
- Conform: audit all target code and layout, `src/` and `tests/` included,
  against `dev/STYLE.md`, not only the diff or the gate's codes.
- Moved: `check.py` and `release_notes.py` from `dev/` to `dev/scripts/`. Move
  the target's files, too, and adapt all references.

## Steps

1. Classify each Copy, Merge and Optional item: identical, missing or differs.
   Skip identical ones silently.
2. A difference explained in the target's `CLAUDE.md` is intended: skip it.
3. Nothing left → report "aligned" and stop.
4. Files: multi-select `AskUserQuestion`, one option per differing file,
   4 per question. Checked = take the reference version; for Merge
   files only the parts the reference owns, named in the label, e.g.
   "pyproject.toml (tool sections only)". Description: one-line diff
   summary.
5. Per unchecked file: multi-select its single changes, one option per hunk
   or TOML table, with a one-line summary each. None checked = keep the
   file.
6. Then one round, only if relevant:
   - GitHub: one question each for releases and CI, not in steps 4 and 5:
     take or skip. Name what the target would lose, e.g. a PyPI job.
   - Conform: fix now, list as next steps, or skip.
   - Coverage: only if below `fail_under`; baseline it or add tests.
7. Apply the choices. Coverage baseline = the measured value; only raise it.
8. Run `uv sync`, `git config core.hooksPath dev/githooks`,
   `uv run dev/scripts/check.py --fix`; fix or report what still fails.
9. `dev/SPEC.md` missing or empty → run the `spec` skill.
10. Show `git status --short`, the reference version used and a one-line
    summary per decision.
