---
title: Show what a call would run with --plan
status: done
type: feature
priority: high
parent: dev-1e4ee0
created_at: 2026-12-27T07:50:37Z
closed_at: 2026-12-27T07:54:18Z
---

Goal: an agent or a person sees the exact commands of a call before it runs.

Items: REQ-PLAN, ADR-ONE-PLANNER.

## Decided

- `--plan` and `--json` are flags of `dev`, so they come before `--`. A task with its own `--json` gets it after `--`, as today.
- The plan is the list that a run executes. Berth is not part of it, because `dev` looks for Berth when a step starts. The weight is.
- Only tasks have a plan. `dev setup --plan` stays an error.
- Releases can keep `--dry-run` for version 0.3. Tasks use `--plan`.

## Tasks

- [x] Print the plan as text and as JSON
- [x] Describe both flags in the help

## Summary of Changes

`dev TASK --plan` prints the steps that a run gets from `dev.plan.plan`, and `--plan --json` prints them as one line of JSON. `dev/preview.blood` holds both forms. The general help describes the flags, and REQ-PLAN is accepted.

- `--json` counts as a flag of `dev` only if `--plan` stands before `--` too, in either order. The hint for another unknown flag keeps both.
- The text quotes a directory and a variable like the words of a command, as `dev list` will. `needs:` names a group although the text has no entry for it.
- `env` shows what `dev.toml` declares. A run always replaces a declared `PWD` with the directory of the step.

Proof: `scripts/check.sh`, `scripts/check-assumptions.sh` and `scripts/test.sh` pass, with 131 tests in the source and none without a pass. The 9 tests in `dev/tests/test_plan.py` all fail on 277b865, the commit before this change.

## After the review

- The tests accept a temporary directory with a space.
- Not changed: a printed command such as `printf --version` can start a builtin of the shell when someone pastes it. The plan shows the exact words that `dev` runs.
