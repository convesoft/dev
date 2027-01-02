---
title: Isolate conflicts and failing submissions without blocking unrelated work
status: in-progress
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-ygk6b2
created_at: 2027-01-01T20:45:38Z
---

Report conflicts with the base to the owner. Defer a conflict with an earlier submission until that submission has a result. Split a failed combined check in queue order. Rebuild after each publication, reuse matching tasks, and keep new arrivals separate. Stop on infrastructure errors.

Propose REQ-MERGE-FAILURE under REQ-MERGE-BATCH and REQ-MERGE-PUBLISH.

- [x] Wait for dev-ygk6b2. Work in `dev/merge_candidate.blood`, `dev/merge_queue.blood`, batch failure tests.
- [x] Keep successful changes moving while reporting actionable failures. Check every rebuilt candidate against its own base.
- [x] **Unit.** Add `test_merge_failure` for a failing pair that passes separately, a bad singleton, a base conflict, a pairwise conflict, and a setup failure. Report the task, tested commit, and log to the affected owner.
- [x] **Live.** Run `dev test test_merge_failure`. On a disposable remote, merge one branch that removes a function and another that adds a caller. The broken combination stays out. A third independent change merges against the latest base.
- [x] **Work count.** Count verification attempts with a fixed base and no conflicts. For two inputs with one failed check allow at most three candidate runs. A setup failure causes zero splits.

## Progress

- A failed batch is split in halves. Each ticket notes its `group`, so a publisher that takes over goes on with the same halves, and later commits stay out.
- A commit that conflicts with an earlier one, or is based on one that is not published, is left out of the batch and gets its own turn later. That costs no check.
- A failed `dev setup`, or a candidate that Git cannot make for another reason, ends the whole batch without a split.
- Work count: two commits that fail together take 3 candidate runs. Four with one bad commit take 5. A failed setup runs once.
- Ruled out: checking each commit alone (N more runs for a batch of N), and a test for conflicts before the batch is made (`build` finds them anyway).
- Also from the second review of #139: `git` no longer gets `DEV_MERGE_BATCH`, and a path with `..` in it is ignored.

## Review 1 and ARM64

Review of 5d590ca found five faults, all fixed with tests, except that the fourth has none:

- A runtime folder with `//` or `/.` in its path stopped commits from joining. Only a last part `..` or `.` is refused now.
- Two splits could give the same group name if somebody submitted a commit again, so a late commit could join a half. The name has the ticket of the publisher now.
- If the candidate had no place, for example on a full disk, each waiting call tried again. The batch ends once now.
- An error of Git or the disk while `dev` reads the candidate split the batch. It ends the batch now. No test: it needs a fault between two calls of Git.
- After the branch moved, a failed setup told a call whose commit was merged meanwhile that nothing was published. That call finds out itself now.

ARM64: 29 of 30 runs of the merge suites passed. The failure was a race in the new setup test, shown with a slow setup and fixed.
