---
title: Prove process control in Blood
status: done
type: task
priority: high
parent: dev-xkd8qa
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-26T23:13:04Z
---

Goal: find out whether Blood 0.0.24 can run a command as reliably as calling it directly. The rest of 0.1 depends on this.

Items: REQ-STREAMS, REQ-EXIT-STATUS, REQ-SIGNALS, REQ-STOP-GROUP, ADR-BLOOD-BINARY.

What the standard library offers, read from its signatures and not yet run:

- `std.sys.SpawnOptions` has `own_group`, inherited streams and `detached`.
- `std.sys.Signals` watches INT, TERM, HUP, QUIT, USR1 and USR2.
- `std.sys.Process.kill` refuses to signal a process group. Forwarding to a group may need FFI.
- No call to hand the terminal to another process group was found. A command in its own group that reads the terminal would then stop with SIGTTIN.

Berth creates no process group or session of its own and forwards signals too. Check that a command under Berth gets each signal once.

## Tasks

- [x] Create the package with the compiler pinned to 0.0.24
- [x] Run a command with inherited input, output and error, including binary data and a closed pipe
- [x] Return the exit status, and 128 plus the signal number for a killed command
- [x] Forward INT, TERM, HUP and QUIT, from another process and from Ctrl-C in a terminal
- [x] Read from the terminal in a command that runs in its own group
- [x] Stop grandchildren, including one that ignores SIGTERM
- [x] Check what happens when the command handles a signal and keeps running, as an interactive program does with Ctrl-C, and record the behavior
- [x] Leave a background process of a normally finished command running
- [x] Run the same checks with `berth` as the command
- [x] Repeat the signal checks at least 100 times and record every failure

## Decided

- `dev` stops the group when a signal ends `dev`, or when a `long_running` task ends. It sends SIGTERM, waits 10 seconds, then sends SIGKILL. After a normal finish, it leaves the group alone.

## Open question

- The draft asks only for "signals and exit status", and it describes the process group for long-running tasks. These details of the requirements are proposals: unchanged streams, status 128 plus the signal number, the signals INT, TERM, HUP and QUIT, no further step after a signal, and a process group for every command. The first three follow Berth. Does the operator accept them?

## Done when

- [x] Each behavior has a repeatable test against a real binary, or this issue records which one Blood cannot do and work stops

## Prototype result, 2026-12-26

Blood 0.0.24 can do this. A throwaway runner of about 200 lines calls `sigtimedwait`, `prctl`, `getpgrp`, `getpid` and `raise` through FFI. The rest comes from the standard library.

Two designs ran against the same cases:

| Case | Command in its own group | Command in the group of the caller |
| --- | --- | --- |
| Streams, 3 MB of random bytes, closed pipe, exit status, 128 plus signal | pass | pass |
| HUP, INT, QUIT and TERM arrive once | pass | pass |
| The same through a Berth slot | not checked | pass |
| SIGTERM stops grandchildren, SIGKILL after 10 s for one that ignores it | pass | pass |
| Background process survives a normal finish | pass | pass |
| Command handles SIGINT and keeps running, `nohup` | pass | pass |
| Ctrl-C arrives once and also stops the calling script, Ctrl-Z and `fg` | pass | pass |
| Pager in a pipeline reads the terminal | pass | pass |
| Command reads the terminal | hangs | pass |
| Caller kills its process group with SIGKILL | command survives | pass |
| Runner inside a runner | leaves processes | pass |

Repeated 100 times without a failure in the group of the caller: each signal, grandchildren, Ctrl-C. Through Berth: 10 times for each signal.

Recommended design: keep the command in the group of the caller, as Berth does. Do not forward a signal that the terminal sent, because the command has it already. After a signal, stop every descendant that is still in that group. `PR_SET_CHILD_SUBREAPER` keeps orphans findable.

Limits:

- A process that moved to its own group or session is left running.
- If only `dev` gets SIGKILL, the command keeps running.
- The design reads `/proc` and is Linux only.

Ruled out: giving the terminal to a separate group. By the rules of job control, it would then be taken from a pager in the same pipeline. This was not run.

## Implementation, 2026-12-26

The operator approved the group of the caller. ADR-CALLER-GROUP records it, and REQ-STOP-GROUP now describes it.

- `dev/process.blood` has `watch`, `run` and `finish`. A signal between two commands is kept, and the next command does not start.
- The package is in `dev/` below a `workspace.blood`, because Blood refuses to load a package that contains a symbolic link, and `CLAUDE.md` is one.
- Two gaps of the prototype are closed. SIGKILL after 10 seconds now also reaches a command that moved to its own session. The search for leftovers must come back empty twice, because `/proc` is not read in one step.
- The four requirements stay `draft` until tasks run through them in dev-1wr0x8.

## Review, 2026-12-26

An independent review of b9ff749 reproduced seven defects and found one weak test.

Fixed:

- Ctrl-C between the last check and the start of the next command was lost, and that command ran to its end. Signals that are pending right after the start now always go on to the command. No automated test covers this, because it needs a debugger to stop `dev` at that moment. With gdb, b9ff749 ran the second command to its end, and the fixed version ended with SIGINT.
- A signal during a later command stopped the daemon of an earlier one.
- A worker below a command that ignores SIGTERM got SIGKILL without SIGTERM. Each process now has its own 10 seconds, so a stop can take 20 seconds.
- A command that suspended only itself left the terminal hanging.
- A process whose first thread had ended counted as gone.
- Without a readable `/proc`, leftovers were ignored. `watch` now refuses. Checked by hand in a mount namespace.
- The test of the 10 seconds could accept an immediate SIGKILL.

Not changed: signalling through pidfds. A process can change its group or be reaped in the microseconds between the look at `/proc` and the signal. A pidfd does not close the first case, and the second needs every process ID to be used once in that time.

Proof: `python3 dev/tests/process_control.py` gives 21 passed. Each signal, Ctrl-C and SIGTERM with grandchildren passed 100 times. Each signal passed 10 times through a Berth slot. Each of eight broken versions of the module fails at least one test.

## Second review, 2026-12-27

A review of e6b1ce2 reproduced five defects. Fixed, the last two with a new test:

- Signals are checked after the search for earlier daemons, directly before the start.
- After SIGTERM, `dev` no longer suspends with its command, so the 10 seconds always end.
- `bg` resumes a command that suspended only itself.

Not changed:

- One Ctrl-C can arrive twice if it comes in the microseconds between the start of the command and the next instruction of `dev`. This was shown only by holding `dev` in a debugger. The other choice there loses the signal.
- An earlier daemon that replaces itself during a later command is stopped with that command. Telling them apart needs one more process for each command. ADR-CALLER-GROUP lists this limit.

`python3 dev/tests/process_control.py` gives 23 passed.
