---
title: Run standard and full checks with dev verify
status: in-progress
type: feature
parent: dev-rrybxw
created_at: 2027-01-01T20:45:36Z
---

Add the built-in `dev verify`. In `[verify]`, `checks` selects the standard tasks and `additional` extends that set for `--full`. Use the existing planner for groups, variants, and project references. Explain how existing tasks named `verify` migrate.

Propose REQ-VERIFY and REQ-VERIFY-PLAN. Reconcile REQ-RESERVED-NAMES and ADR-ONE-PLANNER.

- [ ] Start from `main` after the epic opens. Work in `dev/config*.blood`, `dev/call.blood`, `dev/plan.blood`, `dev/main.blood`, `dev/help.blood`.
- [ ] Support `--plan` in text and JSON. Show the selected tasks and explain an invalid verification set.
- [ ] **Unit.** Add `test_verify` cases for missing, empty, and unknown checks, overlapping needs, no additional tasks, and failure propagation. Invalid plans must stop before any command runs.
- [ ] **Live.** Run `dev test test_verify`. In a fixture compare `dev verify --plan --json` with the actual commands for `dev verify` and `dev verify --full`. The full run includes both sets regardless of the CI environment.
- [ ] **Work count.** Compare with a task group on main. Each shared prerequisite runs once per invocation. Both plan previews start zero task commands.
