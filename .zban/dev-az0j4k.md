---
title: Run the members of a group side by side
status: in-progress
type: feature
parent: dev-bx7y99
discovered_from: dev-922h16
created_at: 2026-12-27T17:04:09Z
---

Goal: a group such as `checks` takes about as long as its slowest member, not the sum of all.

Items: REQ-PARALLEL-STEPS, ADR-PARALLEL-SLOTS. The operator put it back into 0.5 on 2026-12-27 as the first part, because the projects of a monorepo run by the same rules (dev-bx7y99). It needs no projects itself, and mara needs it before it can leave Nx, which is the named repository that ADR-BUILD-ON-DEMAND asks for. Today mara runs `dev checks` as one Nx run, so that its checks run together and take one slot.

- [ ] Members of a group run side by side where `needs` and `weight` allow it
- [ ] The output of each member stays readable, and the memory limit of the machine holds for all of them together
- [ ] A signal reaches all of them, and a failed member stops no other, as REQ-GROUP-FAILURE says
- [ ] The JSON and the plan say the same with one or several at a time

This starts and signals processes, so it gets `thermo-nuclear-review`.

## Rules

The operator agreed to them on 2026-12-27. REQ-PARALLEL-STEPS has them, and ADR-PARALLEL-SLOTS says why.

For mara this means that its checks take a slot each, or none if they are `light`, when they leave the one Nx run (dev-5e2vdh).

The operator gave the word to start on 2026-12-27. On the same day they decided that `shared` steps run one after another on a machine without a settings file, such as a CI runner.
