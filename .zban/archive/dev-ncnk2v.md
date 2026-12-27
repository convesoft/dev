---
title: Run queued tasks in systemd scopes
status: done
type: feature
parent: dev-hk4ag9
blocked_by:
  - dev-6ccztx
created_at: 2026-12-27T13:00:42Z
closed_at: 2026-12-27T13:25:58Z
---

Goal: the memory ceilings and CPU weights of the settings file hold for commands that `dev` queues.

Items: REQ-SCOPE-FAILURE, REQ-SLICE-LIMITS, ADR-MACHINE-SETTINGS, ADR-SCOPE-COMMAND.

A machine changes from Berth to `dev` as a whole (ADR-OWN-QUEUE), so the slices of `dev` share nothing with those of Berth.

- [x] Each queued command runs in a scope below `dev.slice`, or below a slice of `nest_under`
- [x] The limits of the settings file hold on the slices of `dev`, and go away with their line
- [x] Without systemd, the command runs once outside a scope, after one report

## Summary of Changes

- `dev/scope.blood` names the slices, asks systemd through `busctl` and sets the limits. `dev` does not move. It starts itself in the place of the command, has that process moved, and lets it become the command (ADR-SCOPE-COMMAND).
- `dev/machine.blood` turns an amount of memory into bytes. A percentage above 100 and an amount above 64 bits now make the settings file invalid.
- `scripts/check-results.py` lists a skipped test as not run. It fails unless each contract of that test has another test that passed.
- The tests no longer inherit the address of the user's bus, so they cannot create slices on the machine that runs them. Those of `UserManager` use the real manager in a slice with a name of their own.

Cost: a queued `true` took 3.1 ms (median of 100) instead of 0.9 ms on the base commit.

Proof: `scripts/test.sh`, `scripts/check.sh` and `scripts/check-assumptions.sh` pass, `test.sh` also with the user manager hidden.

Tried or ruled out: moving `dev` itself, as Berth does, for the reasons in ADR-SCOPE-COMMAND. One request for several values, because systemd refuses all of them together.

## Review

- Names of slices: declined. `dev.slice`, `dev-*.slice` and `<host>-dev.slice` belong to `dev`, as REQ-SLICE-LIMITS now says.
- Older settings after a wait: declined, and written down in REQ-SLICE-LIMITS.
- `$0` of a script with a relative path, and a first file on the PATH that cannot start: fixed. The waiting process tries the files of the PATH as `posix_spawnp` does. `execvpe` is no replacement, because that of glibc gives a script without a first line to a shell.
- `git init --separate-git-dir` with a linked worktree: declined. `dev.checkout` finds no main checkout there either, because Git does not record it. `paths` can name the Git directory.
- `busctl` that outlives a killed `dev`: fixed. `--timeout` was set already, but does not cover the connection: with a bus that never answers, `busctl` still ran after 40 s. The system now ends it with `dev`.
- Found on the way: a directory that `dev` cannot enter was reported as a failed scope too. Fixed.

Proof: the tests for the fixes fail with the program from before them. `scripts/test.sh`, `scripts/check.sh` and `scripts/check-assumptions.sh` pass.
