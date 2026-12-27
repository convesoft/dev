---
title: Run needs and groups one step at a time
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-p0gjyz
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-26T23:25:58Z
---

Goal: `dev checks` runs everything that must pass before hand-in and shows every result.

Items: REQ-VARIANT-LOCAL, REQ-ARGUMENTS-ONE-STEP, REQ-NEEDS, REQ-NEEDS-ONCE, REQ-GROUP-FAILURE, REQ-GROUP-ARGUMENTS, ADR-NEEDS-ORDERS.

Parallel steps are out of scope.

## Tasks

- [x] Order steps by `needs` and reject cycles and unknown tasks
- [x] Run a shared dependency once
- [x] Continue after a failure, skip dependents and list every result
- [x] Mark each finished requirement `accepted` only when a linked `@mara verifies` test passes.

## Open questions

- Which status does a failed group return? Recommendation: 1.
- May a task with `needs` and a command take arguments? The draft allows arguments for "exactly one selected step". Recommendation: yes. The called task is the selected step, and its dependencies get none.

## Done when

- [x] Tests cover a diamond of dependencies, a failed member with a dependent, and a cycle

## Result

- `dev.plan` lists every needed step once, before the step that needs it. A group is a step without commands and has no line of its own in the results.
- Unknown tasks, unknown variants and cycles in `needs` make `dev.toml` invalid, so they are found by every call.
- A call that runs one command keeps its status. Otherwise a failure gives 1.
- Combining a variant with its task moved to `dev.config`, because both the check of the file and the plan use it.

Proof: `scripts/test.sh` gives 25 and 47 passed. Six broken versions each fail at least one test.
