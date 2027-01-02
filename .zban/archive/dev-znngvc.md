---
title: Let dev-blood see the workspace check instead of --after-check
status: done
type: task
priority: high
parent: dev-rrybxw
discovered_from: dev-rf9n9q
created_at: 2027-01-02T15:54:06Z
closed_at: 2027-01-02T16:24:32Z
---

The user decided on 2027-01-02 to remove `--after-check` before any release contains it. `needs` already runs the check, and the cache already reuses it. The flag only repeats that, and nothing notices a flag without the check.

Proposed design, not yet compared with the code. When `dev` asks a helper for inputs, the request also lists the direct prerequisites that passed or were reused, with their argv and directory. `dev-blood` narrows a build to its package and dependencies only if that list has a `dev-blood check` of the whole workspace from the same root. Otherwise it tracks every member.

If the design does not hold, tell the user before choosing another.

- [x] Show that `dev verify --plan` and a run give the same answer.
- [x] Show how a helper that does not know the new field reacts.
- [x] Show that a check of a single file does not count.
- [x] Update REQ-EXTENSION-INPUTS, REQ-BLOOD-INPUTS and REQ-BLOOD-REUSE first.
- [x] Remove the flag from `dev-blood`, `dev.toml`, docs and tests.
- [x] Give the user a recommendation on a second question, and change nothing before the answer: should `dev-npm` and `dev-cargo` be the build tasks of projects in `npm/` and `cargo/` instead of variants in the root? Known obstacles: the helper describes only tasks that run from the repository root, builds of all projects start side by side while two calls of Blood in one checkout can fail, and a new `dev.toml` there can affect `dev-npm`, `dev-cargo` and releases.

## Summary of changes

The proposed design holds. The planner puts the commands of the direct prerequisites into each step, and the request to an input helper carries them as `passed`. A plan and a run use the same step, so they agree. `dev-blood` narrows a build only after `dev-blood check` without a file from the repository root. The flag is gone from the code, dev.toml, docs and tests. No release contained it.

- Helpers of `dev-blood` that do not know the field ignore it. An older `dev` does not send it, and then every package counts. The protocol is not released yet, so no other helper can depend on the old form.
- A check of one file, from another directory, through a group or by another program does not count.
- `dev checks` passed 886 tests on Linux x86-64. test_blood_reuse builds with the real compiler: an edit in an unrelated package builds nothing with the whole check, and one program without it or with a check of one file. `dev verify --plan` said the same with the whole check and without one.

Recommendation on projects in `npm/` and `cargo/`: they fit better than variants, but not yet. The helper describes only tasks at the repository root, the builds of all projects would start side by side, and `needs` cannot pass the target. dev-mngja5 holds that work. The user decides.
