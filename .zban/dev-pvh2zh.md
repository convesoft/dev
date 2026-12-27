---
title: Keep the time limit if no process can start for the last lines
status: todo
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T22:11:39Z
---

Goal: after SIGTERM, `dev` ends in time, also on a machine that can start no more processes.

A case that the review of the pull request 67 reproduced. A new design of the output of parallel steps can make it moot, so look at dev-az0j4k first.

If `Board.herald` cannot fork, `Stop.tell` in `dev/parallel.blood` writes the lines itself and can block for ever.

Reproduction: two `light` steps with `sleep 30`. Read their start lines, fill a pipe of 4096 bytes on standard error, set `RLIMIT_NPROC` of `dev` alone to 0 with `resource.prlimit`, and send SIGTERM. After 12 seconds, `dev` still waits. Without the limit it ends in that time.

- [ ] Fix it with a test
