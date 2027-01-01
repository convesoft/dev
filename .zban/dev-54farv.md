---
title: Isolate conflicts and failing submissions without blocking unrelated work
status: todo
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-ygk6b2
created_at: 2027-01-01T20:45:38Z
---

Report conflicts with the base to the owner. Defer a conflict with an earlier submission until that submission has a result. Split a failed combined check in queue order. Rebuild after each publication, reuse matching tasks, and keep new arrivals separate. Stop on infrastructure errors.

Propose REQ-MERGE-FAILURE under REQ-MERGE-BATCH and REQ-MERGE-PUBLISH.

- [ ] Wait for dev-ygk6b2. Work in `dev/merge_candidate.blood`, `dev/merge_queue.blood`, batch failure tests.
- [ ] Keep successful changes moving while reporting actionable failures. Check every rebuilt candidate against its own base.
- [ ] **Unit.** Add `test_merge_failure` for a failing pair that passes separately, a bad singleton, a base conflict, a pairwise conflict, and a setup failure. Report the task, tested commit, and log to the affected owner.
- [ ] **Live.** Run `dev test test_merge_failure`. On a disposable remote, merge one branch that removes a function and another that adds a caller. The broken combination stays out. A third independent change merges against the latest base.
- [ ] **Work count.** Count verification attempts with a fixed base and no conflicts. For two inputs with one failed check allow at most three candidate runs. A setup failure causes zero splits.
