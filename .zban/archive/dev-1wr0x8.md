---
title: Run a task with arguments, environment and directory
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-zeqdsx
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-26T23:19:04Z
---

Goal: `dev <task> [args]` gives the same result as the direct command.

Items: REQ-RUN-TASK, REQ-TASK-ARGUMENTS, REQ-ARGUMENT-PLACE, REQ-COMMAND-LIST, REQ-TASK-ENV, REQ-TASK-CWD, REQ-NO-PROMPTS, ADR-ONE-PLANNER, ADR-NO-RUN-COMMAND.

## Tasks

- [x] Build the list of steps as data, separate from the code that starts processes
- [x] Pass arguments at the end or at `{args}`, and everything after `--` unchanged
- [x] Show the form with `--` for an unknown flag
- [x] Apply `env` and `cwd`, and stop a list at the first failure
- [x] Start commands through `dev.process`, and accept REQ-STREAMS, REQ-EXIT-STATUS, REQ-SIGNALS and REQ-STOP-GROUP once their tests run the `dev` binary
- [x] Mark each finished requirement `accepted` only when a linked `@mara verifies` test passes.

## Open questions

- How does `{args}` expand? Recommendation: only as a whole word, each argument becomes one word, and every occurrence is replaced.
- Which directory does a relative `cwd` start from? Recommendation: the repository root.
- Do tasks inherit the whole environment of the caller? Recommendation: yes, as with the direct command.
- Which status does `dev` use for its own errors? Recommendation: 2 for a usage or configuration error. A single step returns its command's status.
- Where do `dev`'s own messages go? Recommendation: standard error only, so output that a script reads stays the same.

## Done when

- [x] Tests run the real binary and compare arguments, output, exit status and working directory with the direct command

## Result

- `dev.call` reads the command line, `dev.plan` turns it into steps without side effects, `dev.execute` runs them through `dev.process`.
- The process tests now run the `dev` binary, so REQ-STREAMS, REQ-EXIT-STATUS, REQ-SIGNALS and REQ-STOP-GROUP are accepted, together with every requirement above that has a test. REQ-NO-PROMPTS stays draft until dev-ysa6z9, when all commands exist.
- `dev` enters the directory of a step itself before it starts a command, because the standard library binds the spawn action for this only on macOS.
- `PATH` in `env` is also used to find the program. `PWD` follows the directory.
- If a signal arrives and the command still succeeds, but later commands of the list are left, the task fails with 128 plus the signal number.
- Tasks with `needs` or only variants are refused until dev-vr9nrg and dev-p0gjyz.

Proof: `scripts/test.sh` gives 25 and 33 passed. Eight broken versions each fail at least one test.

## Review, 2026-12-27

A review of 1bf4fa9 found eight defects. All are fixed, each with a test except the two in the tests themselves:

- Programs are found on the PATH that `dev` inherited, byte for byte, unless the task sets its own.
- A command that is empty without arguments is refused before anything starts.
- The inherited environment keeps bytes that are not UTF-8. An argument with such bytes is refused, because `dev` handles arguments as text and changed them silently before.
- The suggested call keeps a second `--`.
- `PWD` always names the real directory, also if `env` sets it.
- A directory or script that exists but cannot be used gives 126.
- Two tests failed with a space in `TMPDIR` and with `DEV_TEST` set.

`scripts/test.sh` gives 25 and 35 passed.
