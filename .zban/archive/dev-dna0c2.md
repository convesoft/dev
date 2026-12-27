---
title: Check the programs of a repository with dev doctor
status: done
type: feature
parent: dev-1e4ee0
blocked_by:
  - dev-bg74nj
created_at: 2026-12-27T07:50:37Z
closed_at: 2026-12-27T08:07:17Z
---

Goal: someone with a new machine sees at once which programs are missing.

Items: REQ-DOCTOR.

## Decided

- It looks where a task looks: on the `PATH` of the shared `[env]` if there is one, else on that of `dev`.
- It checks only what the repository lists. It does not read programs from the commands.

## Tasks

- [x] Accept `[doctor] programs`
- [x] Add `dev doctor` with its help

## Summary of Changes

- `[doctor] programs` lists names. An unknown key, a wrong type or an empty name is an error. An empty list is allowed, and then `dev doctor` only validates.
- `dev doctor` uses the lookup with which `dev` finds the program of a command, with the shared `[env]` and from the directory of `dev.toml`. The configuration keeps the shared variables for that.
- It names each missing program on standard error with the words that a task uses, and exits with 1. A file that cannot be executed counts as missing. The good result goes to standard output.
- A `PATH` that only one task declares does not count, as decided above.

Proof: `scripts/test.sh`, `scripts/check.sh` and `scripts/check-assumptions.sh` pass. With the old code, all seven tests in `test_doctor.py` and both changed help tests fail. The Blood test "doctor lists the names of programs" does not compile there.
