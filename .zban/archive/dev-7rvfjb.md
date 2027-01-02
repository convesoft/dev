---
title: Restore binaries and reports before dependent tasks start
status: done
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-36ykbq
created_at: 2027-01-01T20:45:37Z
closed_at: 2027-01-02T12:20:31Z
---

Store promised files with contents, relative paths, modes, and original run identity. Restore all required files before reporting success. Preserve unrelated files, exclude scratch files and compiler caches, and keep the original worktree independent.

Propose REQ-CACHE-OUTPUTS and REQ-CACHE-RESTORE. Preserve REQ-NEEDS.

- [x] Wait for dev-36ykbq. Work in `dev/cache*.blood`, `dev/execute.blood`, `dev/parallel.blood`.
- [x] Make restored output paths usable in a different checkout. Report the source run without claiming that a cached test ran again.
- [x] **Unit.** Add `test_cache_outputs` cases for missing and corrupt files, interrupted restoration, unsafe paths, and an unavailable cache. A partial restore never satisfies a dependency. A recoverable miss runs the producer again.
- [x] **Live.** Run `dev test test_cache_outputs`. Build a real executable with the supported toolchain, restore it in a second worktree, and run it. Compare reports and permissions with the first run. Cached test evidence retains its original identity.
- [x] **Work count.** Count producer executions across two worktrees. One cold build, zero warm rebuilds, and one rebuild after removing a required cached file.

## Summary of Changes

A successful task with promised files now leaves a copy of each in `dev-outputs-v1` in the shared Git directory, named by its digest. The pass record (version 2) lists path, permissions and digest. A later run checks all copies first, then replaces each file in one step, and only then reports `reused pass from COMMIT, with N files`. Anything missing, damaged or not writable runs the task.

`dev checks` passed. `test_cache_outputs` covers missing and damaged copies, a restoration that fails after the first file is ready, records with foreign paths, a folder without write permission, opting out, and a dependent step. With the real compiler, one build served two worktrees, the restored program ran, and a new source file caused one more build. Removing a stored copy caused exactly one more run.

Ruled out: links to the stored copies, because an edit in one checkout would change all others. Limits: nothing removes old copies until dev-hwapa1, so that must land before a release. If a promised file lies inside a declared input tree, the first run stores no pass, because the run changed its own inputs.

At f2d538a, a reviewer stored one call's files under the key of another by running both in one checkout, with one slot too, and a linked worktree then restored the wrong file. Each call with promised files now has an entry in `dev-running-v1` in the Git directory of its worktree. Calls that overlap on a file mark each other, and neither stores a pass. Ruled out: a lock that waits, because a task that calls `dev` for the same file would wait for itself, and comparing file metadata, because the other call can write before the command ends. A signal now ends a copy, and nothing is replaced after it. The tests for both fail on f2d538a.
