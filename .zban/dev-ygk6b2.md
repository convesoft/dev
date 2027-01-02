---
title: Keep a merge batch open until the first heavy check gets a slot
status: in-progress
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-wvcd08
created_at: 2027-01-01T20:45:38Z
---

Collect arrivals while the first uncached command that needs a slot waits. Rebuild the candidate and reassess earlier light results after additions. Freeze membership at admission. Use no timer. Close immediately when no slot is needed. Later waits never reopen a closed batch.

Propose REQ-MERGE-BATCH. Preserve REQ-TASK-SLOTS, REQ-QUEUE-FAILURE, and REQ-NEEDS.

- [x] Wait for dev-wvcd08. Work in `dev/merge_queue.blood`, `dev/queue.blood`, `dev/parallel.blood`, `dev/execute.blood`.
- [x] If no uncached command needs a slot, close the batch immediately. Recheck the plan after additions without holding a slot that another prerequisite needs.
- [x] **Unit.** Add `test_merge_batch` for cached, light-only, shared, exclusive, and mixed plans. Cover a queue timeout, no machine settings, and a late submission that invalidates a light pass. Preserve existing slot accounting.
- [x] **Live.** Run `dev test test_merge_batch test_queue`. Hold a slot while A, B, C arrive. Admit them, submit D and E during their run, then F while the second batch waits. Inspect commit parents, task logs, and returned IDs.
- [x] **Work count.** Use six independent submissions with a changed heavy input in each batch. Against six serial runs, expect exactly two heavy runs and two updates. Interrupt zero active checks.

## Progress

- The `dev verify` of the publisher finds its ticket in `DEV_MERGE_BATCH`. A heavy command closes the batch directly before it starts, after a look for a reusable pass. If commits arrived, or a call of the batch ended, it ends with status 76 and marks the ticket, and the publisher builds again. The new check takes the old number in the queue for slots.
- Work count: six commits in two batches led to 2 runs of each heavy check and 2 updates. No running check was stopped.
- Ruled out: closing the batch when the slot is granted (a reused check also takes a slot for a moment), keeping the slot while building again (others could use it), and a new place in the queue (arrivals could delay the merge behind every later command).
- The wait limit for a slot counts anew after each rebuild. Each waiting call has one commit, so this ends.
- 15 runs of `test_merge_queue` and `test_merge_batch` had no failure.

## ARM64

30 runs of the three merge suites on an Apple M1: one failure, in `test_a_signal_during_the_checks_ends_the_merge`. The test sent Ctrl-C when `git` had written its output, while the shell could still wait for it, and then the shell goes on. Without `dev`, 223 of 1500 such signals were lost, and 0 of 1500 after an `echo` of the shell. The test now waits for that, and passed 60 of 60.

## Review 1

Review of 57ffa93 found four faults, all fixed:

- A `dev` that a light check calls itself inherited `DEV_MERGE_BATCH`. It could end for a new candidate while the check went on and passed, or close the batch too early. Commands no longer get the variable.
- A commit that a rebuilt batch left out still counted as a part of it, so a later call that ended went unnoticed and its commit was published. `take` now lets go of it.
- An old or forged value of the variable created folders and could put any number into the queue for slots. It must name a ticket in the folder of the merge queues, and a place must be earlier than a new number.
- A check that fails with status 76 was shown as "starts again". The ticket decides now.

The tests for the first two fail without their fix. 24 runs of the three merge suites under load had no failure.
