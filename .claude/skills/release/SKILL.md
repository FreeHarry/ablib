---
name: release
description: >-
  Release a new or pre-release version - bump, changelog, gate, audit, commit,
  annotated tag. Use when the user asks to release, bump the version or tag.
argument-hint: "[patch|minor|major] [dev|alpha|beta|rc] | stable"
---

# Release

Argument, missing → ask:
- `patch|minor|major`, optionally plus `dev|alpha|beta|rc` (pre-release).
- `dev|alpha|beta|rc` alone: next pre-release of the current one.
- `stable`: finish the current pre-release.

1. Tree must be clean except for the release; otherwise stop and ask.
2. `uv version --bump <part> [--bump <pre>]`; note the new version `V`.
3. Pre-release: skip this step. Stable: complete `[Unreleased]` (add it if
   missing) in `CHANGELOG.md` with the user-visible changes in
   `git log --oneline <last stable v* tag, else last "Release" commit>..`;
   condense (merge similar entries, one line each); rename
   `## [Unreleased]` to `## [V] - YYYY-MM-DD` (today); add no new
   `## [Unreleased]`. Empty sections: delete.
4. `uv run dev/scripts/check.py` must pass.
5. `uv audit --locked`. Findings → stop and report.
6. Show the diff, wait for OK.
7. `git commit -am "Release vV"` and `git tag -a vV -m "Release vV"`.
8. Never push. Say: "Push with `git push --follow-tags`."
9. Optional, only if `release.yml` creates GitHub releases: add "The tag
   creates the GitHub release."
10. Optional, only if `release.yml` publishes to PyPI: add "Then approve the
    `pypi` deployment on GitHub; the upload to PyPI is final."
