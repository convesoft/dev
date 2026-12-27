---
title: "Build version 0.1: run declared tasks"
status: todo
type: epic
priority: high
created_at: 2026-12-26T21:57:15Z
---

Goal: the daily commands of zban run through `dev` with the same results as today.

0.1 has `dev.toml`, tasks, arguments, variants, `env`, `cwd`, signals and exit status, `setup`, and `list --json`. `needs` and groups run one step at a time. Heavy tasks go through Berth. Add nothing from a later version.

This epic is a draft until the operator approves the plan. The issues land in order, one pull request each. If the process prototype fails, stop the epic and tell the operator.

## Done when

- [ ] Every child issue is closed
- [ ] The agreed daily commands of zban give the same results through `dev`
