---
title: Let this repository use dev for every step
status: done
type: task
parent: dev-a5z5we
created_at: 2026-12-27T19:12:10Z
closed_at: 2026-12-27T19:14:25Z
---

Three steps of this repository still go around `dev`:

- `dev npm check` insists on names, though `dev.toml` declares every package with its `platforms`. So `release.yml` repeats six names.
- The job `verify` of `release.yml` runs the built `dev-npm` directly and repeats two names.
- Contributors and CI fetch the grammars of `mara` by hand, although `dev setup` exists for that.

## Tasks

- [x] `dev npm check` without a name checks every package that `dev.toml` declares, with those for each platform
- [x] The job `verify` runs `dev npm verify VERSION` with the pinned programs
- [x] `[setup]` in `dev.toml` fetches the grammars, and CI and AGENTS.md use `dev setup`

`release.yml` can drop the names of `check` only when `.github/tools` pins a release with this change. 0.4.1-rc.1 refuses a call without names.

## Summary of Changes

`dev npm check` without a name checks every package in `dev.toml`. The job `verify` runs `dev npm verify` with the pinned programs. `dev setup` runs `scripts/setup.sh`, in CI too.

Proof: `dev setup`, `dev check`, `dev check --variant assumptions` and `dev test` (365 passed, 0 not run). The new test is `test_check_without_a_name_takes_the_packages_in_dev_toml`.

Ruled out: calling `check` without names in `release.yml` already now, because the pinned 0.4.1-rc.1 refuses it.
