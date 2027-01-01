---
title: Restore binaries and reports before dependent tasks start
status: todo
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-36ykbq
created_at: 2027-01-01T20:45:37Z
---

Store promised files with contents, relative paths, modes, and original run identity. Restore all required files before reporting success. Preserve unrelated files, exclude scratch files and compiler caches, and keep the original worktree independent.

Propose REQ-CACHE-OUTPUTS and REQ-CACHE-RESTORE. Preserve REQ-NEEDS.

- [ ] Wait for dev-36ykbq. Work in `dev/cache*.blood`, `dev/execute.blood`, `dev/parallel.blood`.
- [ ] Make restored output paths usable in a different checkout. Report the source run without claiming that a cached test ran again.
- [ ] **Unit.** Add `test_cache_outputs` cases for missing and corrupt files, interrupted restoration, unsafe paths, and an unavailable cache. A partial restore never satisfies a dependency. A recoverable miss runs the producer again.
- [ ] **Live.** Run `dev test test_cache_outputs`. Build a real executable with the supported toolchain, restore it in a second worktree, and run it. Compare reports and permissions with the first run. Cached test evidence retains its original identity.
- [ ] **Work count.** Count producer executions across two worktrees. One cold build, zero warm rebuilds, and one rebuild after removing a required cached file.
