---
title: Construct one isolated Git merge commit for a batch
status: in-progress
type: feature
parent: dev-rrybxw
created_at: 2027-01-01T20:45:37Z
---

Pin the base and ordered reviewed commit IDs. Build a detached candidate with recorded submodules. Keep the base first and each independent submission as a parent. Preserve the local main branch, index, and worktree. Return conflicting paths.

Propose REQ-MERGE-CANDIDATE. Preserve REQ-RELEASE-NOTES and ADR-RELEASE-FACTS.

- [ ] Start from `main` after the epic opens. Work in new `dev/merge_candidate.blood` and `dev/merge_candidate_tests.blood`.
- [ ] Keep network publication out of candidate construction. Verify the base is the first parent and submitted IDs retain their order.
- [ ] **Unit.** Add Blood tests for one submission, an octopus merge, repeated IDs, already merged commits, and a branch moving after submission. Reject unreviewed extra history.
- [ ] **Live.** Run `dev test` with disposable Git fixtures. Check `git rev-list --parents -1 HEAD` and `dev release plan --json` on the candidate. Verify original IDs and one release note per change. Compare untouched worktrees before and after.
- [ ] **Work count.** Compare with merging the same heads individually. Require one new first-parent commit for three independent heads, zero pushes, and zero leftover worktrees.
