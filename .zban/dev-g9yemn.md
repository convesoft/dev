---
title: Count a step as failed if someone stopped it just before the call
status: todo
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T22:03:57Z
---

Goal: a signal to the process of one step always makes this step fail, as REQ-SIGNALS says.

`Call.settle` in `dev/parallel.blood` decides this when it learns of the end of the step. If a signal to `dev` arrived by then too, it takes the signal of the step for its own. A command that handles the signal and succeeds then counts as passed, and `dev` can exit with 0.

Reproduction: two slots, two `shared` steps that exit with 0 on SIGTERM.

1. When both run, send SIGSTOP to `dev` only. This stands for a `dev` that gets no CPU time for a moment.
2. Send SIGTERM to the process of `a`, as `dev status` shows it, and wait until it ended.
3. Send SIGTERM and SIGCONT to `dev`. Both steps count as passed, and `dev` exits with 0.

An idea: the process of a step can see who sent the signal (`si_pid`), and note only one that is not from `dev` or the terminal.

- [ ] Add a test that fails now
- [ ] Fix it
