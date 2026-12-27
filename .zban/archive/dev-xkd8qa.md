---
title: "Build version 0.1: run declared tasks"
status: done
type: epic
priority: high
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-27T10:19:55Z
---

Goal: the daily commands of zban run through `dev` with the same results as today.

0.1 has `dev.toml`, tasks, arguments, variants, `env`, `cwd`, signals and exit status, `setup`, and `list --json`. `needs` and groups run one step at a time. Heavy tasks go through Berth. Add nothing from a later version.

This epic is a draft until the operator approves the plan. The issues land in order, one pull request each. If the process prototype fails, stop the epic and tell the operator.

## Done when

- [x] Every child issue is closed
- [x] The agreed daily commands of zban give the same results through `dev`

## Summary of Changes

Released as part of 0.2.0. zban runs all its commands through `dev` since zban #136. dev-v2fggm has the comparison.
