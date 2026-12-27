---
title: Build, test and release dev with an installed dev
status: in-progress
type: task
parent: dev-hk4ag9
created_at: 2026-12-27T13:49:06Z
---

Goal: this repository uses `dev` the way it asks other repositories to. Its CI and its release run the tasks of `dev.toml` through an installed, pinned version of `dev`, not through the scripts.

The operator decided on 2026-12-27 that this comes after 0.4.0-rc.1 and before zban moves (dev-5w12md), and that 0.4.0 is released this way.

- [x] The version of `@convesoft/dev` that CI uses is pinned in one place, and a cache keeps it between runs
- [x] `ci.yml` runs `dev check`, `dev check --variant assumptions`, `dev build` and `dev test`
- [x] `release.yml` runs `dev release publish` with the installed version, on both sides of the rehearsal
- [x] AGENTS.md and README.md say so. The scripts stay as what the tasks run
- [ ] 0.4.0 went out this way

Changes to `release.yml` need `thermo-nuclear-review`.

## State on 2026-12-27

`.github/tools` pins `dev`, `dev-npm`, `mara` and `zban` with a lock file, and the action `.github/actions/tools` installs them. CI caches them. The release installs them again in each job, so a job that publishes never uses what another run stored.

Decided: the installed `dev` publishes, not the program of the release itself. A defect in the new program can then not stop its own release. `scripts/test.sh` still tests the new program.
