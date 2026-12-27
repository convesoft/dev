---
title: Queue tasks without Berth
status: done
type: feature
parent: dev-hk4ag9
created_at: 2026-12-27T13:00:42Z
closed_at: 2026-12-27T13:15:08Z
---

Goal: a machine with `~/.config/dev/config.toml` queues tasks in a queue of its own, and `dev` no longer knows Berth.

Items: REQ-TASK-SLOTS, REQ-QUEUE-ORDER, REQ-QUEUE-FAILURE, REQ-NESTED-SLOT, REQ-SLOT-RELEASE, REQ-WAIT-SIGNALS, REQ-MACHINE-LIMITS, REQ-STATUS, ADR-OWN-QUEUE, ADR-QUEUE-SWITCH, ADR-MACHINE-SETTINGS.

- [x] Tickets, order, wait limits, nested calls and signals
- [x] The settings file, with every key of ADR-MACHINE-SETTINGS read and checked
- [x] `dev status`, also with `--json`
- [x] The way through Berth is gone from the code, the tests, CI and the documentation, and ADR-BERTH-FIRST is retired

## Summary of Changes

With a settings file, `dev` queues shared and exclusive tasks itself. Without one, it runs every task directly. Nothing in `dev` knows Berth any more, which is a breaking change for a machine that queued through it.

- `dev/queue.blood` holds the tickets, `dev/machine.blood` the settings file, and `dev/status.blood` the command `dev status`. `share` in `dev/execute.blood` gives a command its slot. A scope of systemd (dev-ncnk2v) belongs in `attempt`, after `share` and before `release`.
- A ticket carries the checkout, the task and the command, so `dev status` needs no look into `/proc`.
- `memory_high`, `memory_max`, `nest_under` and `[project.<name>]` are read and checked, but have no effect yet.
- There is no variable that skips the queue. The weight `light` and a variant with it cover that.
- `dev doctor` reports an invalid settings file with status 1.
- A `dev` that runs another `dev` no longer kills it 10 seconds after SIGTERM, because the inner one can hold the slot. Without this, its command ran on without a slot in 4 of 10 runs.
- A signal that the caller of `dev` blocks no longer stops a command from starting. It goes on to the command.

Proof: `scripts/test.sh` (240 passed, 0 skipped, 311 tests in the source), `scripts/check.sh` and `scripts/check-assumptions.sh` pass. The tests for blocked signals fail without the two changes for them.

Tried or ruled out: sharing the ticket files with Berth 0.1.0 worked in both directions in a test, but the operator decided on 2026-12-27 that the queue has no dependency on Berth.

## Review of a8a3e60

1. Fixed: the number of a ticket came again when the queue was empty, so a process left behind by one command took the slot of the next for its own. The number is now the time since boot in nanoseconds, or one more than the highest in the queue. Ruled out: the last number in the file `lock`, because a missing or damaged number needs a second rule.
2. Kept, and stated in REQ-QUEUE-ORDER: shared tasks that may start at once do so up to one poll apart. A strict order would let one suspended waiter block all.
3. The product was right and the test was wrong. dash clears its signal mask when it starts a program. Built from source (0.5.12), it ends by a blocked SIGHUP in a direct call too, and gave the 129 of CI in the old test. The test now uses a command that keeps its mask, and checks that the signal reaches it.
4. Fixed: `dev doctor` uses the PATH that the machine gives to queued commands, unless `dev.toml` sets one.
5. Fixed: `is_slice` in `dev/machine.blood` refuses what systemd does not accept as the name of a slice.
6. Declined: SIGINT during the last look with `wait_exclusive_secs = 0`, while another process holds the lock for long, can wait up to 3 seconds.
7. Fixed: the umask of the caller no longer counts for the directory and the file `lock`. The directory had the same problem.

Proof: the tests for 1, 4 and 7 fail with the program of a8a3e60 merged with `main`. The queue tests also pass with dash as `sh`.
