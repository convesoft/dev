---
title: Count Ctrl-C just after the end of a single command as cancelled
status: todo
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T23:08:59Z
---

Goal: with one step too, a script does not go on after Ctrl-C.

If the command of a call with one step has ended, but `dev` has not noticed it yet, a Ctrl-C counts as if the command had handled it. `dev` then exits with the status of the command, so `dev a && deploy` goes on. The window is short, unless the machine is busy. The same holds for a second Ctrl-C while `dev` stops what the command left running. `main` had this before dev-az0j4k, which fixed it for calls with several steps.

Reproduction: `a` waits for a file. Start `dev a && echo CONTINUED` in a terminal, suspend `dev`, create the file, wait until the command has ended, press Ctrl-C, and continue `dev`. It prints `CONTINUED`.

`dev.process.run` already says so in `missed`. `run_step` in `dev/execute.blood` ignores it.

- [ ] Fix it with a test

Two similar cases of calls with several steps, which the reviews of the pull request 67 found:

- If a command handles the first Ctrl-C and fails with a status of its own, a second one during the cleanup does not end the script that called `dev`. `dev x && deploy` stops, but `dev x; deploy` goes on. `main` did the same before.
- If two different signals arrive while `dev` stops what a server left running, it learns of them in the order of their numbers. So after SIGTERM and then Ctrl-C, `dev` can exit with 143 instead of ending the script too. The system does not keep the order.
