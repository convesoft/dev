---
title: "Version 0.5: run monorepos without Nx"
status: draft
type: epic
priority: deferred
blocked_by:
  - dev-hk4ag9
created_at: 2026-12-26T21:57:15Z
---

Goal: the first monorepo leaves Nx.

Items: REQ-PROJECT-RUN, REQ-PROJECT-ARGUMENTS, REQ-PROJECT-CWD, REQ-PROJECT-NEEDS, REQ-AFFECTED-PROJECTS, REQ-PARALLEL-STEPS, RISK-MISSING-DEPENDENCY.

Split this issue when the operator starts the version.

## Open questions

- Which monorepo is the first? Mara keeps Nx for now, and ADR-BUILD-ON-DEMAND requires a named repository.
- With `--affected`, when does the repository's own task run in a monorepo?
- How do parallel steps share the terminal, so that their output stays readable?
