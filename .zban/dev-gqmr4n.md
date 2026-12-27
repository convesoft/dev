---
title: Build, test and release dev with an installed dev
status: todo
type: task
parent: dev-hk4ag9
created_at: 2026-12-27T13:49:06Z
---

Goal: this repository uses `dev` the way it asks other repositories to. Its CI and its release run the tasks of `dev.toml` through an installed, pinned version of `dev`, not through the scripts.

The operator decided on 2026-12-27 that this comes after 0.4.0-rc.1 and before zban moves (dev-5w12md), and that 0.4.0 is released this way.

- [ ] The version of `@convesoft/dev` that CI uses is pinned in one place, and a cache keeps it between runs
- [ ] `ci.yml` runs `dev check`, `dev check --variant assumptions`, `dev build` and `dev test`
- [ ] `release.yml` runs `dev release publish` with the installed version, on both sides of the rehearsal
- [ ] AGENTS.md and README.md say so. The scripts stay as what the tasks run
- [ ] 0.4.0 went out this way

Changes to `release.yml` need `thermo-nuclear-review`.
