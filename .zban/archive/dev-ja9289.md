---
title: Keep two tasks of a repository from running at the same time
status: cancelled
type: feature
parent: dev-hk4ag9
blocked_by:
  - dev-6ccztx
discovered_from: dev-v2fggm
created_at: 2026-12-27T01:41:50Z
closed_at: 2026-12-27T15:41:03Z
---

Goal: a repository can say that two of its tasks must not run together, without taking the whole machine.

nx-rust must not run its tests and its e2e suite at the same time. The only way today is the weight `exclusive`, which also stops every other repository. Berth has no such rule, so it belongs to the built-in queue.

## Reasons for Cancelling

The operator decided on 2026-12-27 that this is not needed. The only case was nx-rust, whose instructions say never to run its tests and its end-to-end suite at the same time. That rule has no recorded reason, and nothing was found that the two share. End-to-end runs in different worktrees already use registries of their own. If the rule is only about load, the slots and memory limits of the queue cover it. The two suites were not run together to confirm this.
