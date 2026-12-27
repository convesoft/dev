---
title: Ask systemd only once if steps wait for a slot
status: todo
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T22:55:24Z
---

Goal: after systemd refused a scope, no later command of the same call asks again, as REQ-SCOPE-FAILURE says, also with several steps.

The process of each step gets a copy of `Told` in `dev/scope.blood` when it starts. If the step then waits for a slot, it does not learn that another step was refused meanwhile, and asks again. The user reads the message only once, so this costs time but shows nothing wrong. With a systemd that does not answer, it is up to 5 seconds for each such step.

Reproduction: two slots, another call that holds one, no bus of the user, and two `shared` steps. `strace` shows two calls of `busctl` with `StartTransientUnit`.

- [ ] Fix it with a test, or adapt the requirement
