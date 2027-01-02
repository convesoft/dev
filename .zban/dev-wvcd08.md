---
title: Queue reviewed commits across linked worktrees and show their status
status: in-progress
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-c96h2g
created_at: 2027-01-01T20:45:37Z
---

Let one caller publish for a clone while others register pinned commits in order. Separate clones have separate queues. Show waiting and active submissions in `dev status` and its JSON output. Withdraw an open submission when the caller exits. Preserve a closed batch.

Propose REQ-MERGE-QUEUE and REQ-MERGE-RECOVERY. Extend REQ-STATUS and preserve ADR-NO-DAEMON.

- [x] Wait for dev-c96h2g. Work in new `dev/merge_queue.blood`, `dev/status.blood`, merge command integration.
- [x] Report the same confirmed merge ID to every caller in a successful batch. Keep worker branches intact after a failure.
- [x] **Unit.** Add `test_merge_queue` cases for simultaneous registration, a moved branch, cancellation before and after selection, publisher death, and all callers exiting. Reconcile with the remote before another caller takes over.
- [x] **Live.** Run `dev test test_merge_queue`. Use linked worktrees and a bare remote. Stop the publisher at a controlled boundary. Verify takeover or safe resubmission, accurate status, confirmed IDs for callers, and unchanged worker files.
- [x] **Work count.** Compare concurrent callers with serial submissions. At most one publisher per clone, zero machine slots held by waiters, and zero background processes after the last call.

Note from dev-c96h2g: a `dev merge` that is killed (SIGKILL, power loss) leaves its locked candidate in `$XDG_STATE_HOME/dev/merge`. The queue knows which merges are alive, so it should remove the others with `dev.merge_candidate.remove`.

## Progress

- The oldest live ticket publishes, so there is no separate publisher lock and no takeover protocol. Tickets are in the runtime directory, so `dev status` finds the queues of all clones.
- A batch is everything that waits when the publisher starts. If a batch of several fails, each commit is checked alone in order. dev-54farv replaces that by splitting.
- `dev checks` passed: 901 tests in the source, none not run, none without a pass. `test_merge_queue` has 13 tests with linked worktrees and a bare remote. Six calls at once led to 2 checks and 2 updates.
- Ruled out: tickets in the Git directory (status could not find other clones), and a shared lock for the publisher (the first ticket already says who it is).
