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

Items: REQ-PROJECT-RUN, REQ-PROJECT-ARGUMENTS, REQ-PROJECT-CWD, REQ-PROJECT-NEEDS, REQ-AFFECTED-PROJECTS, RISK-MISSING-DEPENDENCY.

Split this issue when the operator starts the version.

## Open questions

- Which monorepo is the first? mara needs no projects (dev-5e2vdh), and ADR-BUILD-ON-DEMAND requires a named repository.
- With `--affected`, when does the repository's own task run in a monorepo?

Steps side by side moved to dev-az0j4k.

`--affected` leaves `dev` before 1.0 (dev-yw30x7). If monorepos come, a way to skip projects without a change is designed here.
