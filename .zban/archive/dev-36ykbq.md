---
title: Reuse matching successful checks across linked worktrees
status: done
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-jkfgaf
created_at: 2027-01-01T20:45:37Z
closed_at: 2027-01-02T10:58:56Z
---

Fingerprint the resolved invocation, effective inputs, tools, platform, and consumed prerequisite results. Handle file contents, modes, submodules, additions, and removals. Store successful output-free results with duration and origin. Leave tasks with outputs uncached until restoration works.

Propose REQ-CACHE-KEY and REQ-CACHE-PASS. Preserve REQ-TASK-ENV and REQ-NEEDS.

- [x] Wait for dev-jkfgaf. Work in `dev/execute.blood`, `dev/parallel.blood`, new `dev/cache*.blood`.
- [x] Report whether a task executed or reused a pass. Never write raw environment values into a reusable record.
- [x] **Unit.** Add `test_cache` cases for changed arguments, focused versus full tests, environment, compiler, modes, and ignored inputs. Cover a file changing during execution, interrupted writes, and two concurrent writers. Unknown inputs, failures, and publishing never qualify.
- [x] **Live.** Run `dev test test_cache` in two trusted linked worktrees. Reuse an identical pass across paths. Change one input and observe a fresh run. Confirm a separate clone or an external PR cannot supply a trusted pass.
- [x] **Work count.** Count executions of the same check in both worktrees. Two ordinary runs on main become one execution and one hit. Each changed input causes exactly one new execution.

## Summary of changes

Implemented REQ-CACHE-KEY and REQ-CACHE-PASS for described checks with no promised outputs. Trusted local callers opt in with DEV_CACHE=1. The shared execution path covers grouped checks without changing prerequisite order. Passes are published atomically in the common Git directory after input revalidation.

At 2a87fe8, PATH="/usr/bin:$PATH" dev checks passed all 787 tests. dev test test_cache test_cache_files test_cache_store passed all 28 cases with the built binary, including clone isolation, CI bypass, changed inputs, cancellation, simultaneous writers and failed prerequisites. Both Mara comparisons to 948244a completed with 32 new passing cases.

Three requests across two linked checkouts with one edit ran three times at 948244a and twice at 2a87fe8, with three descriptions in both trials. A commit-only key misses dirty and ignored files. Real submodule and file edits prove those invalidate passes. A fixture reproducing reuse for ordinary clean and publish tasks led to an explicit bypass. Tasks with outputs still run until restoration is available.

At 1cf8863, review reproduced a reusable pass after a grouped step lost output, SIGXFSZ during publication or progress reporting, and three stale hits involving working directories or PATH. At 0f5d319, dev checks passed 795 cases including all 36 targeted cache CLI tests. Both Mara comparisons to 948244a completed. A group now publishes only after output succeeds. The file-limit tests passed with a long TMPDIR. Working directories must resolve within the worktree and tool identities include both invocation and resolved paths. All three stale cases now execute and return 42 in the second checkout. Ordinary checkout-local tools reuse the pass. The worktree container mode no longer affects tree identity, and a pending stop is checked before announcing a miss.

## Default reuse and review fixes

Reuse is now on by default for local calls, as the operator decided. `DEV_CACHE=0`, or any value but `1`, opts out. CI stays excluded.

At 54dcf7c, two reviewers reproduced stale passes when two external directories linked to one shared program, working directories that crossed a link or left the checkout before `..` led back, and a call that ignored SIGTERM while nobody read standard error and then exited 0 on a hit. The fingerprint now resolves the directory of the invoked program as the system does. The working directory is checked one part at a time. The progress report waits for a reader without hiding a signal.

The five path cases and the signal case fail on the old code. `dev checks` passed 802 tests. Ruled out: lexical normalization of paths, because `sub/..` can leave the checkout through a link.
