---
title: Run servers and watchers as long_running tasks
status: done
type: feature
priority: high
parent: dev-1e4ee0
created_at: 2026-12-27T07:50:37Z
closed_at: 2026-12-27T07:54:29Z
---

Goal: a repository declares its server or watcher, and nothing of it stays behind.

Items: REQ-LONG-RUNNING, ADR-LONG-RUNNING-WEIGHT.

## Tasks

- [x] Accept `weight = "long_running"` on a task and a variant, and show it in `dev list`
- [x] Never queue it
- [x] Stop what a command left running when it ends without a signal too
- [x] Refuse a `needs` entry that names one, after its variant is combined with the task
- [x] Update the docs that name the known weights

## Summary of Changes

- `weight = "long_running"` works on a task and a variant, and `dev list` shows it. Such a step never goes through Berth.
- When one of its commands ends without a signal too, `dev` stops what the command left in the process group, then returns the status of the command. Daemons of earlier commands stay.
- A `needs` entry whose combined weight is `long_running` makes `dev.toml` invalid. The message says why and what to do.
- REQ-LONG-RUNNING is accepted. `docs/queue.mara.md` and `docs/processes.mara.md` already described the weight, so only its status changed.

Proof:

- `scripts/test.sh`: 104 program tests passed, 0 failed, 0 skipped, and each of the 129 tests in the source has a pass. `scripts/check.sh` and `scripts/check-assumptions.sh` pass.
- 9 deliberate faults each make the tests for them fail: queue the step, never stop the rest, stop it for every weight, stop earlier daemons, do not stop after a signal, accept the need, use the weight of the task instead of the variant, remember a checked long_running step, and list a wrong weight.

Choices:

- A group with `weight = "long_running"` is refused in `needs` too, although the weight of a group has no other effect.
- The case that waits for SIGKILL runs beside the existing ones in `test_sigkill_follows_after_ten_seconds`, so the suite does not wait longer.

Known limit, as after a signal: a process that moved to another process group is not stopped.

## Fixes after the review

- The queue tests no longer wait up to 30 seconds for a task that still runs.
- ADR-CALLER-GROUP names one more limit: a process that a daemon of an earlier command starts through a process that has ended counts as part of the later command. This was so after a signal before.
