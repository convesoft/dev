---
title: Run the members of a group side by side
status: done
type: feature
parent: dev-bx7y99
discovered_from: dev-922h16
created_at: 2026-12-27T17:04:09Z
closed_at: 2026-12-27T20:23:35Z
---

Goal: a group such as `checks` takes about as long as its slowest member, not the sum of all.

Items: REQ-PARALLEL-STEPS, ADR-PARALLEL-SLOTS. The operator put it back into 0.5 on 2026-12-27 as the first part, because the projects of a monorepo run by the same rules (dev-bx7y99). It needs no projects itself, and mara needs it before it can leave Nx, which is the named repository that ADR-BUILD-ON-DEMAND asks for. Today mara runs `dev checks` as one Nx run, so that its checks run together and take one slot.

- [x] Members of a group run side by side where `needs` and `weight` allow it
- [x] The output of each member stays readable, and the memory limit of the machine holds for all of them together
- [x] A signal reaches all of them, and a failed member stops no other, as REQ-GROUP-FAILURE says
- [x] The JSON and the plan say the same with one or several at a time

This starts and signals processes, so it gets `thermo-nuclear-review`.

## Rules

The operator agreed to them on 2026-12-27. REQ-PARALLEL-STEPS has them, and ADR-PARALLEL-SLOTS says why.

For mara this means that its checks take a slot each, or none if they are `light`, when they leave the one Nx run (dev-5e2vdh).

The operator gave the word to start on 2026-12-27. On the same day they decided that `shared` steps run one after another on a machine without a settings file, such as a CI runner.

## Summary of Changes

`dev` runs each step of a call that has several in a copy of itself, so slots, scopes, signals and cleanup work as for a single step. The first process decides what starts and holds no slot. A printer for each step moves its output from a pipe to a file without a name and prints the block. New files: `dev/parallel.blood`, `dev/output.blood` and `dev/tests/test_parallel.py`.

Settled here, and written into the items:

- Without a valid settings file, and inside the slot of a call above, `shared` steps run one after another. The operator decided the first part.
- The input of the steps is empty. A `long_running` step runs last and alone, with the terminal, because nobody could see a server otherwise.
- The wait limit of a step does not count while another step of the same call runs in the queue. Otherwise a long step would push the next one out of its turn, or let an `exclusive` one give up.
- If `dev` cannot keep or print all output, the step fails.

CI needs no change and no setting of its own. A workflow can write `slots` into the settings file. Not done, because the queue is off without that file: turning it off for `CI=true`.

Proof: `dev checks` with the new program, all passed, with 386 program tests. The new tests passed 6 times in a row, 16 at once. The static program is tested by CI, because the machine used here has no musl.

Measured on 2026-12-27, alone on the machine, 3 runs each:

| Group | Before | After |
| --- | --- | --- |
| `dev checks` here | 26.3 to 26.6 s | 26.2 to 26.3 s |
| Three `light` steps of 2 s (1 run) | 6.0 s | 2.0 s |

This repository gains nothing worth naming: `test` takes 26.4 s of it, and the two other checks 0.2 s together.

Ruled out: one process for all steps, because it cannot tell which step an orphan belongs to. A file as the output of a step, because `echo x >/dev/stderr` would empty it.

Items: REQ-PARALLEL-STEPS, ADR-PARALLEL-SLOTS, ADR-STEP-PROCESS, REQ-STREAMS, REQ-SIGNALS, REQ-QUEUE-FAILURE, REQ-VARIANT-SELECT, ADR-CALLER-GROUP.

The review by another model found five defects, all fixed with tests: lost output could count as success, a step that held a slot could wait for a slow reader, a stuck printer led to the end of daemons of earlier steps, Ctrl-C ended the process that reads on for a detached daemon, and SIGTERM limited the time of a step also if the caller blocks it.

Bash can miss Ctrl-C in a loop of short commands: 18 of 3000 runs without `dev`, and 4 of 3000 with `dev` before this change. So the test of Ctrl-C uses one long command.

The second review found three defects, all fixed with tests: the list of results could wait for ever for a reader after SIGTERM, a step that only waited to be printed kept others from starting, and a step of the same call restarted the wait limit instead of pausing it.

Repeats of the tests found one more: a step that had already failed counted as hit by a later signal while its output was still being printed, so `dev` returned the wrong status. Fixed with a test. `test_needs.py` now checks the order that `needs` promises, not one exact order.

One more test of Ctrl-C hung in about 1 of 40 runs of the suite. The process list shows that `dev` got the signal and that Bash went on with its loop. The test now uses one long command.

Proof: `dev checks` passed with 393 program tests, and the tests of steps passed 24 times in a row, 4 suites at once.

The third review found four defects, all fixed with tests: after SIGTERM to a server, `dev` could wait for ever for a reader, a signal while `dev` announced a server could crash it, a printer that was stopped at the time limit broke the output of a daemon, and a step without output waited until that of another step was printed.

Kept: a step starts only when the output of those that it needs is printed. Otherwise it could run although lost output makes one of them fail.

Proof: `dev checks` passed with 397 program tests, and the tests of steps passed 24 times in a row, 6 suites at once.

The fourth review found three defects with one-page pipes, very long names and a second signal after SIGTERM. Two had one cause: `dev` asked the system whether a write to its output has to wait, and the answer is not reliable. Now a process of its own writes the lines of `dev`, so neither the step nor the time limit depends on that answer. The third: the time limit depended on the last signal, so SIGHUP after SIGTERM took it back.

Ruled out: asking with `poll` before a write, for the reason above.

Proof: `dev checks` passed with 399 program tests, and the tests of steps passed 24 times in a row, 6 suites at once.

The fifth review found three defects, all fixed with tests: a signal to the process of one step, as `dev status` shows it, let the steps that need it start if its command handled the signal, unread output took the list of results along after SIGTERM, and lost errors took the standard output along.

Settled here: a signal to the process of one step stops only that step, which then counts as failed.

Proof: `dev checks` passed with 402 program tests, and the tests of steps passed 24 times in a row, 6 suites at once.

The sixth review found one defect, fixed with a test: after SIGKILL to the process of one step, the call waited for everything that the step had left running. Now the step ends at once. If `dev` itself is killed, the output of the commands still appears, as before.

Proof: `dev checks` passed with 403 program tests, and the tests of steps passed 24 times in a row, 6 suites at once.

The seventh review found one defect, fixed with a test: with `>log 2>log`, lines of `dev` overwrote the output of steps, because the file was opened twice. Now everything goes through one of the two if both lead to the same place.

Proof: `dev checks` passed with 406 program tests, and the tests of steps passed 24 times in a row, 6 suites at once.

The eighth review found that the same case still lost output if a `long_running` step took part. Now `dev` joins both outputs at the start of a call with several steps if they lead to the same place, so steps, servers and its own lines share one position. Two tests needed three CPU threads and now need two.

Proof: `dev checks` passed with 407 program tests, and the tests of steps passed 24 times in a row, 6 suites at once, and with two CPUs.

The ninth review found two defects, both fixed with tests: the order of the output was lost with `2>/dev/tty`, because a terminal has more than one name, and the processes that wait for output woke up hundreds of times per second. `poll` was declared with a count, but Blood passes the length of a slice by itself, so the count arrived as the time limit.

Proof: `dev checks` passed with 409 program tests, and the tests of steps passed 24 times in a row, 6 suites at once, and with two CPUs.

The tenth review found one narrow case: with the two sides of a pseudoterminal as outputs, both went to one side. Fixed with a test, as was its remark about a zombie for each quiet step.

From the next review on, only what a user meets in normal work, in CI or when they cancel a call blocks the merge. Other findings become issues.

Proof: `dev checks` passed with 410 program tests, and the tests of steps passed 24 times in a row, 6 suites at once.

The eleventh review found one blocking defect, fixed with a test: if a step failed on its own just before the signal, `dev` could exit with its status. Now the process of each step notes whether the signal arrived while it ran, because `dev` can learn of both at the same time. Two findings that do not block became issues of their own.

Proof: `dev checks` passed, and the tests of steps passed 24 times in a row, 6 suites at once.

The twelfth review found one blocking defect, fixed with a test: after a signal to the process of one step and a later one to `dev`, the exit status came from the first. Now a step counts for the status only if `dev` had a signal when the step ended. Two findings that do not block became issues.

## Ctrl-C while only printing is left

The thirteenth review found that Ctrl-C can count as success. If all commands have ended and `dev` still prints, no step is left that the signal could stop, so `dev` exits with 0, and `dev all && echo CONTINUED` goes on. On `main`, the command itself waits for the terminal, and Ctrl-C ends it.

Reproduction: `a` runs `sh -c 'seq 100000; touch a-done'`, `b` runs `touch b-done`, both `light`, and `all` needs them. Start `bash -c 'dev all && echo CONTINUED'` in a pseudoterminal, read nothing for 0.6 seconds, write the byte 3 to it, and read the rest after 0.1 seconds.

It was not patched, because most defects of the reviews were in the part that prints through helper processes. The operator decided for a simpler design instead.

## The simpler design

The operator approved the simpler design, including its downside: after SIGKILL to `dev`, output that is not printed yet is lost, and what still runs can fail at its next write. ADR-ONE-PRINTER records it.

- `dev` reads the output of all steps, keeps it in files without a name, and sets the order. For each block it starts one short process that writes it, one at a time. The old printers, the `herald`, `Board` and the lock are gone.
- A signal that comes when only printing is left cancels the call.

Tests that changed because they only made sense for the old design:

- The unit test of a printer and a worker that end in either order. `end_of` replaces it, because `dev` always sees the end of the step first.
- The end of `test_killed_dev_frees_the_slots_of_every_step`, which expected output after SIGKILL to `dev`.
- `test_quiet_steps_cost_nothing` expects two processes, not four.

Before the merge:

- [x] Build, run all tests, and repeat those of `Parallel` and `Needs`
- [x] Show that `test_ctrl_c_cancels_a_call_that_only_prints` fails with a build of e06fa86
- [x] Close dev-7t3bs5, dev-ph1vdg and dev-pvh2zh if `test_lost_lines_of_dev_fail_no_step`, `test_dev_says_when_nothing_can_read_on` and `test_no_process_left_to_print` pass
- [x] After a run of the tests, no process of theirs is left. The loops of the tests waited for ever if their folder was deleted first, so they now end without `dev.toml`
- [x] Fresh independent review of the pushed commit

## Reviews of the simpler design

The fourteenth to eighteenth review each found that a signal at an awkward moment was lost or counted for the wrong step: just after the end of a command, during the cleanup, before the process of a step was ready, or while a server ended. Each one is fixed with a test that fails on the build before it.

The cause was one premise: that `dev` can find out which command a signal hit, and excuse the call if that command handled it. It cannot, because the end of a command and the signal arrive in any order. So the rule changed, and REQ-PARALLEL-STEPS has it: after a signal, a call with several steps never succeeds. A step that failed while the signal reached it gives the status. Otherwise the signal does.

- Visible change: if every command handles the signal and succeeds, the call now ends with 128 plus the signal, or by SIGINT, and no longer with 0. `dev build && dev deploy` must not go on after Ctrl-C.
- Exception: a `long_running` step that handles the signal and succeeds, because that is how a server is stopped.
- A signal that the caller of `dev` blocks is passed on and changes nothing else.

Ruled out: marking each signal with the step that it hit. Three versions of it failed in reviews.

Changed tests, because the rule changed:

- `test_handled_signal_does_not_hide_a_failure` expects 143 and not 1: the step had failed before the signal.
- `test_signal_reaches_every_step_once` and `test_ctrl_c_arrives_once_and_stops_the_calling_script` expect the end by SIGINT.

The nineteenth review of eb8a2ac found nothing that blocks. Its findings about blocked signals are in dev-s0tm6z.

Proof for eb8a2ac: all 433 program tests passed with the static program, and each of the 607 tests in the source has a pass. `dev check` and the variant `assumptions` passed, as did CI on x86-64 and ARM64. Compared with `main` at 00ba98a, no contract lost a test. PR 67 has the result of the repeats. The later merge of `main` only brought #85, which changes `cargo/` and its tests.
