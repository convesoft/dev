---
title: Define when dev may reuse a task result
status: done
type: task
parent: dev-rrybxw
created_at: 2027-01-01T20:45:33Z
closed_at: 2027-01-01T20:58:10Z
---

Allow dev to reuse completed work across trusted worktrees of one clone. Keep intermediate compilation and dependency resolution with native tools. Separate output consumption from `needs` that only orders commands.

Revisit GOAL-NATIVE-TOOLS, ADR-SCOPE and ADR-AFFECTED-BY. Propose ADR-TASK-CACHE and REQ-CACHE-ELIGIBILITY.

- [x] Start from `main` after the epic opens. Work in `docs/product.mara.md`, `docs/projects.mara.md`, `docs/task-order.mara.md`.
- [x] Decide which tasks can opt into reuse and which must always run. Keep native commands usable without `dev`.
- [x] **Unit.** In `dev check --variant assumptions`, validate the new decision alongside ADR-NEEDS-ORDERS. Cover checks, output-producing tasks, unknown inputs, and remote side effects in the decision table.
- [x] **Live.** Compare `dev checks --plan --json` with `dev build --plan --json`. Record which results would need files, which would need only a pass, and why publishing must always run.
- [x] **Work count.** Compare both plans with the base. This decision changes zero commands or dependencies.

Compared with the activation commit 36d0a14. Both `dev checks --plan --json` and `dev build --plan --json` were byte-identical before and after the decision. The two check steps need only a pass. Tests must restore their reports. The build must restore three executables and their licenses in dist. A cached pass cannot publish a package to a registry.

`PATH="/usr/bin:$PATH" dev checks` passed all 727 tests, including the assumptions check. Mara reported only the intended changes to the scope and project selection decisions. No obligations or tests were lost. Ruled out inferring inputs from Git or from ordering alone. REQ-CACHE-ELIGIBILITY stays draft until the cache has enforcement.
