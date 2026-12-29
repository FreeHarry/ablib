---
name: spec
description: >-
  Create, derive or update dev/SPEC.md, the project spec. Use for a new
  project, when adopting an existing codebase, or after module boundaries
  changed.
---

# Spec

`dev/SPEC.md` is the only spec. Sections: Purpose, Modules, Data flow,
Decisions. Max 80 lines. One line per entry.

## New project

Interview the user, one question at a time: purpose, users, inputs, outputs,
constraints. Then write the file and show it.

## Existing project

1. Derive deterministically first: `git ls-files`, `[project.scripts]`,
   imports between modules (`grep -rn "^from \|^import " src`).
2. Write Modules and Data flow from that.
3. Purpose and Decisions: propose, mark each as `(proposed)`, ask the user.

## Update

1. `git diff --stat <last spec change>..` to find changed modules.
2. Update only the affected lines. Never rewrite user decisions.
