---
title: Use dev in mara, nx-rust and berth
status: done
type: task
parent: dev-1e4ee0
blocked_by:
  - dev-y991aa
created_at: 2026-12-27T07:50:37Z
closed_at: 2026-12-27T10:24:31Z
---

Goal: the daily commands of these repositories run through `dev`, and the agent skills read them from `dev list --json`.

Ask the operator before changing these repositories or the shared skills. The epic has notes from a trial in three of them.

The operator agreed on 2026-12-27 to this order: use `dev` in the repositories, then change the skills, then remove the commands from `t3.json`. Each repository gets a pull request that the operator merges. They also decided that the one in zban waits for 0.2.0, which is out.

Tasks follow the table in `docs/variants.mara.md`, such as `dev check --variant assumptions` and `dev verify cli`. The operator then changed the order: the skills change first and read only `dev list --json`, and each repository drops the commands from `t3.json` in the same pull request.

## Rollout

For each repository, the operator agrees on a plan first. Then a dedicated thread in that project makes the change.

| Repository | State on 2026-12-27 |
| --- | --- |
| dev | Done: `t3.json` is deleted |
| zban, berth, mara | Done: zban #136, berth #18, mara #440 |
| nx-rust | Done: nx-rust #193 |
| ripple | Left for later by the operator: dev-mzw8fr |

## Summary of Changes

zban, berth, nx-rust and mara declare their commands in `dev.toml`. Each thread compared every `dev` command with the direct one, for a pass and for a failure, and found the same exit status and test counts. No defect of `dev` itself was found. `docs/command-line.mara.md` was corrected in three places. The lessons for the setup skill are in the increment repository.
