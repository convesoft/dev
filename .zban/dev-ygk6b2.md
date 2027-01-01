---
title: Keep a merge batch open until the first heavy check gets a slot
status: todo
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-wvcd08
created_at: 2027-01-01T20:45:38Z
---

Collect arrivals while the first uncached command that needs a slot waits. Rebuild the candidate and reassess earlier light results after additions. Freeze membership at admission. Use no timer. Close immediately when no slot is needed. Later waits never reopen a closed batch.

Propose REQ-MERGE-BATCH. Preserve REQ-TASK-SLOTS, REQ-QUEUE-FAILURE, and REQ-NEEDS.

- [ ] Wait for dev-wvcd08. Work in `dev/merge_queue.blood`, `dev/queue.blood`, `dev/parallel.blood`, `dev/execute.blood`.
- [ ] If no uncached command needs a slot, close the batch immediately. Recheck the plan after additions without holding a slot that another prerequisite needs.
- [ ] **Unit.** Add `test_merge_batch` for cached, light-only, shared, exclusive, and mixed plans. Cover a queue timeout, no machine settings, and a late submission that invalidates a light pass. Preserve existing slot accounting.
- [ ] **Live.** Run `dev test test_merge_batch test_queue`. Hold a slot while A, B, C arrive. Admit them, submit D and E during their run, then F while the second batch waits. Inspect commit parents, task logs, and returned IDs.
- [ ] **Work count.** Use six independent submissions with a changed heavy input in each batch. Against six serial runs, expect exactly two heavy runs and two updates. Interrupt zero active checks.
