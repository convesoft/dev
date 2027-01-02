---
title: Let dev-blood see the workspace check instead of --after-check
status: todo
type: task
priority: high
parent: dev-rrybxw
discovered_from: dev-rf9n9q
created_at: 2027-01-02T15:54:06Z
---

The user decided on 2027-01-02 to remove `--after-check` before any release contains it. `needs` already runs the check, and the cache already reuses it. The flag only repeats that, and nothing notices a flag without the check.

Proposed design, not yet compared with the code. When `dev` asks a helper for inputs, the request also lists the direct prerequisites that passed or were reused, with their argv and directory. `dev-blood` narrows a build to its package and dependencies only if that list has a `dev-blood check` of the whole workspace from the same root. Otherwise it tracks every member.

If the design does not hold, tell the user before choosing another.

- [ ] Show that `dev verify --plan` and a run give the same answer.
- [ ] Show how a helper that does not know the new field reacts.
- [ ] Show that a check of a single file does not count.
- [ ] Update REQ-EXTENSION-INPUTS, REQ-BLOOD-INPUTS and REQ-BLOOD-REUSE first.
- [ ] Remove the flag from `dev-blood`, `dev.toml`, docs and tests.
- [ ] Give the user a recommendation on a second question, and change nothing before the answer: should `dev-npm` and `dev-cargo` be the build tasks of projects in `npm/` and `cargo/` instead of variants in the root? Known obstacles: the helper describes only tasks that run from the repository root, builds of all projects start side by side while two calls of Blood in one checkout can fail, and a new `dev.toml` there can affect `dev-npm`, `dev-cargo` and releases.
