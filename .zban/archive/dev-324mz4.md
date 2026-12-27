---
title: Undo setup with dev cleanup
status: done
type: feature
parent: dev-1e4ee0
blocked_by:
  - dev-bg74nj
created_at: 2026-12-27T07:50:37Z
closed_at: 2026-12-27T08:05:55Z
---

Goal: a repository declares what removes the things that its setup created outside the checkout.

Items: REQ-CLEANUP.

## Tasks

- [x] Accept `[setup] cleanup`, also without `run`
- [x] Add `dev cleanup` with its help

## Summary of Changes

- `[setup] cleanup` is a command or a list like `run`, and can stand without it. `[setup]` with neither is still an error.
- `dev cleanup` and `dev setup` are one request and one step with different commands, so order, first failure, directory, queue, variables and `DEV_MAIN_CHECKOUT` have one implementation.
- `dev setup` without `run` says that there is nothing to do and succeeds. REQ-SETUP says so now.
- The shared `[env]` and `[setup] env` reach cleanup, which dev-bg74nj left open.

Proof: `scripts/test.sh`, `scripts/check.sh` and `scripts/check-assumptions.sh` pass. With the old code, the five new tests in `test_setup.py` and both changed help tests fail. The Blood test "cleanup is a command or a list and can stand without run" does not compile there.
