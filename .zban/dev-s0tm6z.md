---
title: Let a blocked signal change nothing in a single step either
status: todo
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-28T00:04:22Z
---

Goal: a signal that the caller of `dev` blocks reaches the commands and changes nothing else, in every kind of call.

Three cases remain. All need a caller that blocks signals and then starts `dev`, and the first two also need a second signal within a short time. The nineteenth review of dev-az0j4k found them.

1. A blocked signal hides an earlier Ctrl-C while a command runs. `dev.process.run` keeps only the last signal in `stopped_by`, and `dev/parallel.blood` ignores it if it is blocked. Reproduction: start `dev` with SIGQUIT blocked and a group of two steps. Send SIGINT, wait until the handler of a command runs, send SIGQUIT, and let the command exit with 42. `dev` ends by SIGINT instead of exiting with 42. A server gives 1. If both signals go to the process of one step only and its command succeeds, the steps that need it start.
2. Two blocked signals during one cleanup: `dev` reports the first, `main` before dev-az0j4k reported the last. Reproduction: a `long_running` task with two commands, SIGHUP and SIGQUIT blocked, both sent while `dev` cleans up after the first command. The status is 129, and was 131.
3. A blocked SIGTERM still limits the time of a step. `main` had this before dev-az0j4k. Reproduction: block SIGTERM, start a Python command that runs for 11 seconds, and send SIGTERM to `dev`. The command is killed after 10 seconds.

- [ ] Keep the last unblocked signal apart from the blocked ones in `dev.process.run`
- [ ] Decide whether a blocked SIGTERM may limit the time, and write it into REQ-WAIT-SIGNALS
- [ ] A test for each case
