---
title: Print the output of steps in the order in which they ended
status: todo
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T22:55:24Z
---

Goal: the blocks of output come in the order in which the steps ended, as REQ-PARALLEL-STEPS says, also if `dev` got no CPU time for a moment.

`dev` asks the system for ended children with `waitid(P_ALL)` in `Call.run` of `dev/parallel.blood`. If several ended since the last look, the system names the oldest child first, not the one that ended first.

Reproduction: two `light` steps `a` and `b`. Suspend `dev`, let `b` end and then `a`, and continue `dev`. The block of `a` comes first.

- [ ] Decide whether the order matters here, or change the requirement
- [ ] Fix it with a test
