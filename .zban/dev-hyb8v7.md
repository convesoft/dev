---
title: Define when dev may reuse a task result
status: in-progress
type: task
parent: dev-rrybxw
created_at: 2027-01-01T20:45:33Z
---

Allow dev to reuse completed work across trusted worktrees of one clone. Keep intermediate compilation and dependency resolution with native tools. Separate output consumption from `needs` that only orders commands.

Revisit GOAL-NATIVE-TOOLS, ADR-SCOPE and ADR-AFFECTED-BY. Propose ADR-TASK-CACHE and REQ-CACHE-ELIGIBILITY.

- [ ] Start from `main` after the epic opens. Work in `docs/product.mara.md`, `docs/projects.mara.md`, `docs/task-order.mara.md`.
- [ ] Decide which tasks can opt into reuse and which must always run. Keep native commands usable without `dev`.
- [ ] **Unit.** In `dev check --variant assumptions`, validate the new decision alongside ADR-NEEDS-ORDERS. Cover checks, output-producing tasks, unknown inputs, and remote side effects in the decision table.
- [ ] **Live.** Compare `dev checks --plan --json` with `dev build --plan --json`. Record which results would need files, which would need only a pass, and why publishing must always run.
- [ ] **Work count.** Compare both plans with the base. This decision changes zero commands or dependencies.
