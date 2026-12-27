---
title: Use dev in mara, nx-rust, berth and ripple
status: in-progress
type: task
parent: dev-1e4ee0
blocked_by:
  - dev-y991aa
created_at: 2026-12-27T07:50:37Z
---

Goal: the daily commands of these repositories run through `dev`, and the agent skills read them from `dev list --json`.

Ask the operator before changing these repositories or the shared skills. The epic has notes from a trial in three of them.

The operator agreed on 2026-12-27 to this order: use `dev` in the repositories, then change the skills, then remove the commands from `t3.json`. Each repository gets a pull request that the operator merges. They also decided that the one in zban waits for 0.2.0, which is out.

Tasks follow the table in `docs/variants.mara.md`, such as `dev check --variant assumptions` and `dev verify cli`. The operator then changed the order: the skills change first and read only `dev list --json`, and each repository drops the commands from `t3.json` in the same pull request.

## Rollout

For each repository, the operator agrees on a plan first. Then a dedicated thread in that project makes the change.

| Repository | State on 2026-12-27 |
| --- | --- |
| dev | `t3.json` is deleted |
| zban | The plan is agreed. It starts after zban #134 is merged, because both may change `AGENTS.md` |
| berth, nx-rust, mara | Next, one at a time, each with its own plan. mara keeps `t3.json` for its worktree hook |
| ripple | Not cloned on the development machine |
