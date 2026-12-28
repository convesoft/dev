---
title: Say so if nothing can read on for a background process
status: done
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T22:11:39Z
closed_at: 2026-12-27T22:41:33Z
---

Goal: a background process that a step leaves running can write on, or the user learns that it cannot.

A case that the review of the pull request 67 reproduced. A new design of the output of parallel steps can make it moot, so look at dev-az0j4k first.

If `read_on` in `dev/output.blood` cannot fork, it says nothing. The next write of the background process then fails with EPIPE.

Reproduction: a `light` step forks a child that calls `setsid`, keeps standard output and waits for a file. A step `true` needs it. Set `RLIMIT_NPROC` of the printer alone to 0, let the step end, and create the file after `dev` ended. The child gets EPIPE, although both steps passed.

- [x] Fix it with a test

## Summary of Changes

If `dev` cannot start the process that reads on, it now says that what the steps left running can fail when it writes (dev-az0j4k).

Proof: `test_dev_says_when_nothing_can_read_on` passes, also with the static program.
