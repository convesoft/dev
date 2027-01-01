---
title: Run standard and full checks with dev verify
status: done
type: feature
parent: dev-rrybxw
created_at: 2027-01-01T20:45:36Z
closed_at: 2027-01-01T21:01:28Z
---

Add the built-in `dev verify`. In `[verify]`, `checks` selects the standard tasks and `additional` extends that set for `--full`. Use the existing planner for groups, variants, and project references. Explain how existing tasks named `verify` migrate.

Propose REQ-VERIFY and REQ-VERIFY-PLAN. Reconcile REQ-RESERVED-NAMES and ADR-ONE-PLANNER.

- [x] Start from `main` after the epic opens. Work in `dev/config*.blood`, `dev/call.blood`, `dev/plan.blood`, `dev/main.blood`, `dev/help.blood`.
- [x] Support `--plan` in text and JSON. Show the selected tasks and explain an invalid verification set.
- [x] **Unit.** Add `test_verify` cases for missing, empty, and unknown checks, overlapping needs, no additional tasks, and failure propagation. Invalid plans must stop before any command runs.
- [x] **Live.** Run `dev test test_verify`. In a fixture compare `dev verify --plan --json` with the actual commands for `dev verify` and `dev verify --full`. The full run includes both sets regardless of the CI environment.
- [x] **Work count.** Compare with a task group on main. Each shared prerequisite runs once per invocation. Both plan previews start zero task commands.

On the candidate, `dev test test_verify` passed 8 cases and `PATH="/usr/bin:$PATH" dev checks` passed all 735 tests. The final focused run with DEV set to the candidate passed 9 cases including the added publication guard. Mara showed no lost checks or links.

Compared a group built from 36d0a14 with the same tasks selected by verification. Both JSON plans had identical command steps and dependencies. Each ran prep, first and second once. Text and JSON previews created no log. Tests compare standard and full execution with both plans, including CI=true. Kept the shared planner and group failure semantics. A failing command with status 7 is reported as such, the group returns 1 and its dependent never starts.

Review reproduced a standard run accepting a release-only task in additional. Both modes now validate both sets through the publish guard. The regression failed before the fix and passed afterward. `dev test test_verify` passed 9 cases and `PATH="/usr/bin:$PATH" dev checks` passed all 736 tests.
