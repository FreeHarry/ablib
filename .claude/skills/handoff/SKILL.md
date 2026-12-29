---
name: handoff
description: >-
  Save the session state to dev/HANDOFF.md, or resume from it. Use when the
  user wants to pause, continue later, resume, or the context is nearly full.
argument-hint: "[resume]"
---

# Handoff

## Save (`/handoff`)

Overwrite `dev/HANDOFF.md` with exactly these sections, bullets only:

1. **Goal**: one line.
2. **Decisions**: what the user decided, with reason.
3. **Done**: changed files, commits (hash + subject).
4. **Next**: ordered steps, each verifiable.
5. **Open**: questions waiting for the user.

Rules:
- Facts only; no code copies; reference `file:line`.
- Run `git status --short` and record uncommitted files under **Done**.
- Max 60 lines.

## Resume (`/handoff resume`)

1. Read `dev/HANDOFF.md`, run `git status --short` and `git log --oneline -5`.
2. Report differences between the file and the repo.
3. Summarize Goal, Next and Open in max 8 lines and wait for the user's OK.
