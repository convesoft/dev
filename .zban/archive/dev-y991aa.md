---
title: Use dev in this repository
status: done
type: task
parent: dev-1e4ee0
blocked_by:
  - dev-324mz4
  - dev-jrtd3f
  - dev-dna0c2
created_at: 2026-12-27T07:50:37Z
closed_at: 2026-12-27T08:25:29Z
---

Goal: the commands of this repository run through `dev`.

Items: ADR-HOOKS-ONLY.

`t3.json` keeps its test and check commands until the agent skills read `dev list --json`.

## Tasks

- [x] Write `dev.toml` with the commands of `AGENTS.md`
- [x] Compare each with its direct form, for a pass and for a failure
- [x] Name the `dev` commands in `AGENTS.md`

## Summary of Changes

`dev.toml` declares `test`, `check`, `check:assumptions`, `checks`, `build` and `install`, and `AGENTS.md` names them. The version is 0.2.0, because the file uses `[doctor]`, which 0.1.0 refuses.

Proof: for `check` and `check:assumptions`, the output and the status are the same as those of the script. The same holds for a `check` that fails with 1 and a `test` that fails with 2. `dev checks` passed all 182 tests in 25 s.

CI keeps calling the scripts, because it builds `dev` first.
