---
title: Share env between tasks and set it in setup
status: done
type: feature
parent: dev-1e4ee0
blocked_by:
  - dev-6h7zct
discovered_from: dev-v2fggm
created_at: 2026-12-27T01:41:50Z
closed_at: 2026-12-27T08:00:33Z
---

Goal: a repository writes a variable that all its commands need only once.

In Mara three tasks repeat `env = { NX_DAEMON = "false", NX_USE_LOCAL = "true" }`. `[setup]` does not know `env`, so its command starts with the program `env`. A top-level `[env]` is refused. Variants do inherit the `env` of their task.

## Tasks

- [x] Decide between a top-level `[env]` and something smaller, and write the requirement
- [x] Accept a top-level `[env]`
- [x] Let `[setup]` have `env`

Item: REQ-SHARED-ENV. A top-level `[env]` is the smallest form, because a repository then writes the variable once. `dev list` shows the combined values of each task.

## Summary of Changes

- `dev.toml` accepts a top-level `[env]`, and `env` in `[setup]`. `parse` puts the shared variables before those of each task and of setup, and the last value counts, as between a task and its variant. The run and `dev list` need no rule of their own.
- `DEV_MAIN_CHECKOUT` in `[env]` or `[setup] env` is an error, like `PWD`, because `dev setup` always replaces it. In `env` of a task it stays allowed, because `dev` does not set it there and the value counts.
- The configuration holds setup as a type `Setup` with `run` and `env`, which can later get a cleanup command. `[setup]` with only `env` is still an error.
- Ruled out: combining in `settings_of` and `combine`. The list, the planner and setup would each have to pass the shared variables.
- `dev cleanup` does not exist yet. dev-324mz4 has to check that it gets these variables.

Proof: `scripts/test.sh`, `scripts/check.sh` and `scripts/check-assumptions.sh` pass. With the old code, these fail: `test_shared_environment`, `test_shared_and_own_environment`, `test_list_combines_the_shared_variables` and the Blood test "shared variables and those of setup follow the rules of env".
