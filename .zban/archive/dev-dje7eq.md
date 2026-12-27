---
title: Send heavy tasks through Berth
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-1wr0x8
  - dev-vr9nrg
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-26T23:32:20Z
---

Goal: builds started through `dev` keep sharing the machine as they do today.

Items: REQ-WEIGHT, REQ-NO-QUEUE, REQ-TASK-SLOTS (for groups; the built-in queue completes it in 0.4), ADR-BERTH-FIRST.

Berth's agent hook sees only the command the agent types. `dev test` matches no Berth rule, so the `cargo test` inside it would skip the queue unless `dev` calls Berth itself.

## Tasks

- [x] Run a `shared` task with `berth` and an `exclusive` task with `berth --exclusive`
- [x] Run `light` tasks, and every task on a machine without Berth, directly
- [x] Check that a group and its scheduling hold no slot while members wait for theirs
- [x] Check that a nested `dev` call does not wait for a second slot
- [x] Check that signals and exit status survive Berth, including its status 75
- [x] Mark each finished requirement `accepted` only when a linked `@mara verifies` test passes.

## Decided

- 0.1 supports `light`, `shared` and `exclusive`, with `shared` as the default.
- zban declares its debug tests and checks `light`, because they skip Berth today.
- Until 0.2 adds `long_running`, a server is declared `light`. No task has a time limit.

## Open question

- With Berth, each command of a list takes its own slot, not the task as a whole. Recommendation: accept this until 0.4.

## Done when

- [x] `berth status` shows a slot during a `shared` task and none during a `light` one
- [x] The same `dev.toml` works with `berth` absent from `PATH`

## Result

- `dev` starts a `shared` command as `berth -- COMMAND` and an `exclusive` one as `berth --exclusive -- COMMAND`. `light` tasks, and all tasks on a machine without Berth, start directly.
- Berth itself lets a nested call run inside the slot of its caller, so `dev` needs no code for that.
- A program that does not exist starts directly. `dev` then reports it at once instead of after a wait.
- As recommended, each command of a list takes its own slot. REQ-TASK-SLOTS stays a draft until 0.4, when `dev` has its own queue.
- Proof: `scripts/test.sh` runs `dev/tests/test_queue.py`. A stand-in checks how Berth is called. The real Berth, with a queue of its own and one slot, checks `berth status`, nested calls, status 75, SIGINT and SIGTERM.
- Four broken versions each fail at least one test: weights ignored, `--exclusive` dropped, no check for a missing program, `light` as the default.
- CI has no Berth, so its three real tests are skipped there.

## Fixes after the second review

- Ctrl-C also ends the script that called a queued task. Berth reports the signal as status 130, and `dev` now treats that as the signal.
- 10 seconds after SIGTERM, `dev` kills the command and not Berth, so the command keeps its slot until it is dead.
- A PATH entry that is not valid UTF-8 no longer hides Berth. Only executable files count as Berth or as the program.
- The last look for a signal comes right before the start, after PATH is set. Checked with GDB: SIGTERM during the second `setenv` started one more process before and none now.
- Tests also pass as a background job, and hide only `berth` and not its directory.
- Not fixed here: plain `berth` hangs the terminal too when its command suspends itself. ADR-BERTH-FIRST lists this and two other limits.
- Proof: `scripts/test.sh`, 61 passed with the real Berth 0.1.0. Four of these tests fail on the code before the fix.

## Fix after the third review

- `dev` recognises Berth by the slot that it gave to its child, and not by the name of its file. A Berth installed as `berth-0.1.0` behind a link lost the slot 10 seconds before the command was killed. The test uses such a name now, and fails on the code before the fix.

## Fix after the fourth review

- `dev` recognises Berth by the file that the process runs (device and inode of `/proc/PID/exe`), and only for a command that it queued itself.
- Ruled out: the file name, because Berth can be installed under another one, and `BERTH_SLOT` of the child, because the command can change it and Berth can run a command without a slot. A command cannot change which file its parent runs.
- Two tests cover this: a versioned Berth with a command that removes `BERTH_SLOT`, and an unusable runtime directory. Both fail on the version before.

The review of a311d07 found two cases where the command could lose its slot at the 10 second limit: an update that removes the program that the npm launcher started, and a task that itself calls `berth`. Berth is now recognised in both, and each has a test that failed before. The queue tests also pass with Berth from npm (8 of 8).
