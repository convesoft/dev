---
title: Run the members of a group side by side
status: draft
type: feature
parent: dev-bx7y99
discovered_from: dev-922h16
created_at: 2026-12-27T17:04:09Z
---

Goal: a group such as `checks` takes about as long as its slowest member, not the sum of all.

Items: REQ-PARALLEL-STEPS. The operator put it back into 0.5 on 2026-12-27 as the first part, because the projects of a monorepo run by the same rules (dev-bx7y99). It needs no projects itself, and mara needs it before it can leave Nx, which is the named repository that ADR-BUILD-ON-DEMAND asks for. Today mara runs `dev checks` as one Nx run, so that its checks run together and take one slot.

- [ ] Members of a group run side by side where `needs` and `weight` allow it
- [ ] The requirement says how they share slots, the memory limit and the terminal, so that the output of each stays readable
- [ ] A signal reaches all of them, and a failed member stops no other, as REQ-GROUP-FAILURE says
- [ ] The JSON and the plan say the same with one or several at a time

This starts and signals processes, so it gets `thermo-nuclear-review`.

## Direction

- Each normal task takes a slot, so the slots of the machine set the limit, and no option for a number is needed. A `light` task neither waits for a slot nor takes one. An `exclusive` task runs alone.
- Proposed for the output: a short line when a step starts, and its whole output as one block when it ends.

## Open questions

- Light tasks take no slot, so nothing limits them. How many may run at once, for example in a repository with 50 projects?
- On a machine with one slot, normal tasks still run one after another. Is that right for mara, whose checks run together in one slot today (dev-5e2vdh)?
- Does a single step still write to the terminal directly, so that progress bars and questions work?

Wait for the word of the operator.
