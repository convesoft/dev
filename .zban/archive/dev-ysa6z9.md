---
title: List tasks as text and JSON, and add help
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-p0gjyz
  - dev-vr9nrg
  - dev-dje7eq
  - dev-b0c4y9
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-26T23:41:56Z
---

Goal: people and agents can find every command of a repository without reading `dev.toml`.

Items: REQ-LIST, REQ-HELP, REQ-NO-PROMPTS, ADR-HOOKS-ONLY.

## Tasks

- [x] Print tasks and variants with `dev list`
- [x] Print the same facts with `dev list --json`
- [x] Give every command `--help` with an example
- [x] Mark each finished requirement `accepted` only when a linked `@mara verifies` test passes.

## Open questions

- What does the JSON contain? Recommendation: the name, commands, `needs`, `weight` and variants of each task.
- What does `dev` without arguments do? Recommendation: print the help, with status 0.

## Done when

- [x] A test compares the JSON of a sample `dev.toml` with every task and variant in it

## Result

- `dev list` prints each task and variant with its commands, needs and weight. `dev list --json` prints the same facts: `{"tasks": [{"name", "run", "needs", "weight", "variants"}]}`. `run` holds the words of each command, with the declared arguments in place.
- A group has no commands, so its `weight` is `null`.
- `dev`, `dev --help` and `dev COMMAND --help` print help with an example and status 0. `dev TASK --help` shows what the task runs. After `--`, `--help` goes to the task.
- Proof: `scripts/test.sh` runs `dev/tests/test_list.py`, which compares the JSON and the text of a sample `dev.toml` in full. It also checks that no command reads its input.
- Four broken versions each fail at least one test: variants without the values of their task, `--help` taken after `--`, no `{args}` in the list, and a read of the input.

## Fixes after the review

- The help of a task asks the planner which calls it accepts. It no longer shows arguments for a group, or a variant as optional when the task runs only as one. `test_help_shows_only_calls_that_work` also runs each example.
- Declined: `dev build --bad --help` prints the help with status 0 and does not report the unknown flag. Nothing runs, and the help shows the correct call. Other command lines do the same.
