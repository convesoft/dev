---
title: Prove the cache and merge queue together on a disposable remote
status: todo
type: task
parent: dev-rrybxw
blocked_by:
  - dev-54farv
  - dev-hwapa1
  - dev-xtqk8z
created_at: 2027-01-01T20:45:38Z
---

Compare separate branch checks with the same six changes in linked worktrees. Exercise the real cache, scheduler, and Git publication path. Leave production credentials, branch rules, and handoff instructions alone.

Exercise REQ-CACHE-RESTORE, REQ-MERGE-BATCH, REQ-MERGE-RECOVERY, and REQ-CI-GREEN. Record any unmet contract before adoption.

- [ ] Wait for dev-54farv, dev-hwapa1, dev-xtqk8z. Work in `dev/tests/test_merge_pilot.py` and disposable integration fixtures.
- [ ] Attach a side-by-side comparison for the same workload and list any remaining adoption blockers.
- [ ] **Unit.** Add `test_merge_pilot` assertions for exact commit ancestry, per-caller outcomes, unchanged worker trees, report origin, and executable modes. Include a lost reply and an invalidated earlier pass.
- [ ] **Live.** Run `dev test test_merge_pilot` and `dev checks`. Compare the merged tree and restored artifacts with a fresh run. Confirm that a stale candidate cannot publish and a retry cannot duplicate a merge. Attach the command log and CI evidence.
- [ ] **Work count.** Report wait times, batch sizes, actual task executions, hits, and retries for cold and warm runs. Require two heavy runs for the controlled six submissions, zero duplicate publications, and zero disagreements with fresh checks.
