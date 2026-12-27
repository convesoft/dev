---
title: Queue any command with dev exec
status: done
type: feature
parent: dev-hk4ag9
blocked_by:
  - dev-6ccztx
created_at: 2026-12-27T13:15:23Z
closed_at: 2026-12-27T13:19:32Z
---

Goal: a one-off heavy command, or one in a repository without `dev.toml`, waits in the queue like a task.

Items: REQ-EXEC, ADR-EXEC, REQ-RESERVED-NAMES.

`exec` becomes a reserved name, which breaks a repository with a task of that name. So it ships in 0.4.0 with the queue.

## Summary of Changes

`dev exec [--exclusive] [--] COMMAND [ARGUMENT...]` runs a command as one step of weight shared or exclusive. It takes the path of queued tasks (`dev.execute.run`), so there is no second one for order, wait limits, nested calls, signals and the exit status.

- `parse_exec` in `dev/call.blood` reads the flags before the command. It runs before the search for `--help`, because a later `--help` belongs to the command.
- The step runs in `.`, and `PWD` keeps the value of the caller. An absolute path would replace a `PWD` that goes through a link.
- `exec` is a reserved name for tasks. That breaks a repository with a task `exec`, which must rename it.

Proof: `scripts/test.sh` (250 passed, 0 skipped, 321 tests in the source), `scripts/check.sh` and `scripts/check-assumptions.sh` pass. The new tests are in `dev/tests/test_exec.py`.

Limits: a directory or an argument that is not valid UTF-8 is an error, as everywhere in `dev`.
