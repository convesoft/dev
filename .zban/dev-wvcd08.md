---
title: Queue reviewed commits across linked worktrees and show their status
status: todo
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-c96h2g
created_at: 2027-01-01T20:45:37Z
---

Let one caller publish for a clone while others register pinned commits in order. Separate clones have separate queues. Show waiting and active submissions in `dev status` and its JSON output. Withdraw an open submission when the caller exits. Preserve a closed batch.

Propose REQ-MERGE-QUEUE and REQ-MERGE-RECOVERY. Extend REQ-STATUS and preserve ADR-NO-DAEMON.

- [ ] Wait for dev-c96h2g. Work in new `dev/merge_queue.blood`, `dev/status.blood`, merge command integration.
- [ ] Report the same confirmed merge ID to every caller in a successful batch. Keep worker branches intact after a failure.
- [ ] **Unit.** Add `test_merge_queue` cases for simultaneous registration, a moved branch, cancellation before and after selection, publisher death, and all callers exiting. Reconcile with the remote before another caller takes over.
- [ ] **Live.** Run `dev test test_merge_queue`. Use linked worktrees and a bare remote. Stop the publisher at a controlled boundary. Verify takeover or safe resubmission, accurate status, confirmed IDs for callers, and unchanged worker files.
- [ ] **Work count.** Compare concurrent callers with serial submissions. At most one publisher per clone, zero machine slots held by waiters, and zero background processes after the last call.

Note from dev-c96h2g: a `dev merge` that is killed (SIGKILL, power loss) leaves its locked candidate in `$XDG_STATE_HOME/dev/merge`. The queue knows which merges are alive, so it should remove the others with `dev.merge_candidate.remove`.
