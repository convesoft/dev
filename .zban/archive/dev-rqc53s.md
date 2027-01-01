---
title: Construct one isolated Git merge commit for a batch
status: done
type: feature
parent: dev-rrybxw
created_at: 2027-01-01T20:45:37Z
closed_at: 2027-01-01T21:06:01Z
---

Pin the base and ordered reviewed commit IDs. Build a detached candidate with recorded submodules. Keep the base first and each independent submission as a parent. Preserve the local main branch, index, and worktree. Return conflicting paths.

Propose REQ-MERGE-CANDIDATE. Preserve REQ-RELEASE-NOTES and ADR-RELEASE-FACTS.

- [x] Start from `main` after the epic opens. Work in new `dev/merge_candidate.blood` and `dev/merge_candidate_tests.blood`.
- [x] Keep network publication out of candidate construction. Verify the base is the first parent and submitted IDs retain their order.
- [x] **Unit.** Add Blood tests for one submission, an octopus merge, repeated IDs, already merged commits, and a branch moving after submission. Reject unreviewed extra history.
- [x] **Live.** Run `dev test` with disposable Git fixtures. Check `git rev-list --parents -1 HEAD` and `dev release plan --json` on the candidate. Verify original IDs and one release note per change. Compare untouched worktrees before and after.
- [x] **Work count.** Compare with merging the same heads individually. Require one new first-parent commit for three independent heads, zero pushes, and zero leftover worktrees.

Compared with 36d0a14 in disposable repositories. `PATH="/usr/bin:$PATH" dev checks` passed 732 tests including 5 new Blood cases. Both Mara comparisons completed without losses. Git reported the base and the three pinned heads in order. `dev release plan --json` on that detached candidate listed three changes, each with its original short ID once. Merging those heads individually added three first-parent commits. The batch added one. No pushes, remote main unchanged, and the worktree list returned to its original state.

Used Git's three-way merge for each one-parent change without committing intermediate states. A single commit-tree operation preserves the original parents. This gives per-submission conflict paths and keeps the release history readable. The implementation is private to dev.merge_candidate until the queue calls it. No lint exceptions or production publishing path were added.

Independent review found a missing submodule test and an activation failure for names containing `=`. The new disposable submodule test failed on 64d90f1. Git split `-c` at the first equals sign. With `--config-env` the pinned revision is checked out even when the submodule is inactive locally and its upstream has advanced. The shared configuration and worktree list are unchanged after cleanup. `dev exec blood test dev/merge_candidate_tests.blood` passed all six cases. `PATH="/usr/bin:$PATH" dev checks` passed all 733 tests on this branch and all 742 in combination with main at 073321a.
