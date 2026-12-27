---
title: Keep two tasks of a repository from running at the same time
status: todo
type: feature
parent: dev-hk4ag9
blocked_by:
  - dev-6ccztx
discovered_from: dev-v2fggm
created_at: 2026-12-27T01:41:50Z
---

Goal: a repository can say that two of its tasks must not run together, without taking the whole machine.

nx-rust must not run its tests and its e2e suite at the same time. The only way today is the weight `exclusive`, which also stops every other repository. Berth has no such rule, so it belongs to the built-in queue.
