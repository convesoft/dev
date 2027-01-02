---
title: Let dev-blood describe tasks of a project folder
status: todo
type: feature
priority: low
discovered_from: dev-znngvc
created_at: 2027-01-02T16:22:52Z
---

The user prefers `dev-npm` and `dev-cargo` as build tasks of projects in `npm/` and `cargo/` over variants of the root. Start only after the user decides. See the recommendation in dev-znngvc.

- [ ] Describe a task that runs in a folder below the repository root, with Blood's workspace around it.
- [ ] Let a build of three projects run one Blood command at a time.
- [ ] Give each build the target of the machine without an argument, because `needs` passes none.
