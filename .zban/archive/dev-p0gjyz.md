---
title: Run variants of a task
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-1wr0x8
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-26T23:21:10Z
---

Goal: one task covers its build profiles, environments and test modes.

Items: REQ-VARIANT-KEYS, REQ-VARIANT-SELECT, REQ-VARIANT-ONLY, REQ-VARIANT-LOCAL, REQ-ARGUMENTS-ONE-STEP.

`extends` is out of scope.

## Tasks

- [x] Merge a variant with its task
- [x] Run several variants one after the other
- [x] List the known variants for an unknown or missing one
- [x] Refuse task arguments with more than one variant
- [x] Mark each finished requirement `accepted` only when a linked `@mara verifies` test passes.

## Open questions

- If a variant replaces `run`, do the task's own `args` still apply? The draft does not say. Recommendation: no, they belong to the replaced command.
- Where do declared `args` go when `run` is a list? Recommendation: the same rule as for command line arguments. They need `{args}`, otherwise the file is invalid.
- In which order do arguments follow the command? Recommendation: the task's `args`, the variant's `args`, then the arguments of the call.
- After one of several variants fails, do the others run? Recommendation: yes, as in a group.

## Done when

- [x] Tests cover each merge rule and each refusal with the real binary

## Result

- `--variant a,b` and `--variant=a,b` work anywhere before `--`. A repeated name runs once.
- A failed step does not stop the next one. With several steps, `dev` lists each result on standard error and exits with 1 if one failed. A single step keeps the status of its command. After a signal, nothing more starts.
- REQ-VARIANT-LOCAL and REQ-ARGUMENTS-ONE-STEP stay draft until `needs` exist, in dev-vr9nrg.

Proof: `scripts/test.sh` gives 25 and 39 passed. Five broken versions each fail at least one test.
