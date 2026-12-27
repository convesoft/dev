---
title: Treat lost lines of dev the same at every moment
status: done
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T22:03:57Z
closed_at: 2026-12-27T22:41:32Z
---

Goal: whether a step fails does not depend on when `dev` tells the user about it.

If standard error cannot be written, such as on a full disk, `Board.herald` in `dev/output.blood` ignores that for the lines of `dev`, for example that a step starts. If the step ends before a herald took the lines, `Lane.print` writes them together with the output, and the same error fails the step. What needs it is then skipped.

Reproduction: one slot, standard error to `/dev/full`, `a` runs `sh -c 'echo safely; sleep .1'`, and `b` needs `a` and runs `sh -c 'echo more; sleep .1'`.

1. Hold the slot with another call, start `dev b`, and wait until `a` waits in the queue.
2. Release the slot. Both run, and `dev` exits with 0.
3. Repeat it, but suspend the printer of `a` before the slot is free, and continue it when the worker of `a` has ended. `b` is skipped, and `dev` exits with 1.

The message that a step runs outside a systemd scope goes to the standard error of the step, so it fails the step too. Decide whether that is right. The tests run without systemd, so they need a way around this message.

- [x] Lost lines of `dev` fail no step, at any moment
- [x] A test for it

## Summary of Changes

The new design of dev-az0j4k (ADR-ONE-PRINTER) fixes this. A process of its own prints the lines of `dev`, and nothing asks whether it could. Only lost output of a step fails the step, which includes its heading.

Decided: the message about the missing scope is a line of `dev` too, so it fails no step.

Proof: `test_lost_lines_of_dev_fail_no_step` passes, also with the static program.
