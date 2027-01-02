---
title: Limit the run time of a task, without its wait in the queue
status: todo
type: feature
created_at: 2026-12-29T15:50:05Z
---

Goal: a hung task ends by itself and frees its slot, and the time it waited in the queue does not count.

## Context

- `wait_shared_secs` and `wait_exclusive_secs` limit only the wait. A running task has no limit, so a hung one keeps its slot until somebody stops it.
- The user's machines now wait up to 900 seconds for a shared slot, so hung tasks in all slots delay others for up to 15 minutes.
- The time limit of an agent's tool call covers wait and run together. The agent cannot know how long the wait will be, so only `dev` can limit the run alone.
- Until then, `dev exec timeout 20m COMMAND` limits the run only, and `timeout` around `dev` also counts the wait.

## Proposal

A key of a task in `dev.toml`, for example `timeout_secs = 1200`, counted from the moment the task has its slot. The name and the points below are open until the requirement is locked.

## Tasks

- [ ] Decide what the limit covers: each command or the whole task, members of a group, `needs`, variants and nested `dev` calls
- [ ] Decide whether `long_running` refuses the key, and whether `dev exec` gets an option
- [ ] Decide the exit status, which must differ from 75 (no slot for an exclusive task)
- [ ] Lock the requirement in `docs/` before writing code
- [ ] On the limit, stop the command and what it left running as after a signal, free the slot, and name the task and the limit in the message
- [ ] Test that the wait does not count, that a command which ignores SIGTERM still ends, and that the next task gets the slot
- [ ] Get `thermo-nuclear-review`, because this changes code that signals processes
