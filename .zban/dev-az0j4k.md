---
title: Run the members of a group side by side
status: draft
type: feature
discovered_from: dev-922h16
created_at: 2026-12-27T17:04:09Z
---

Goal: a group such as `checks` takes about as long as its slowest member, not the sum of all.

Items: REQ-PARALLEL-STEPS. It was planned for 0.5 with the monorepos (dev-bx7y99), but it needs no projects, and mara needs it before it can leave Nx (ADR-BUILD-ON-DEMAND asks for a named repository). Today mara runs `dev checks` as one Nx run, so that its checks run together and take one slot.

- [ ] Members of a group run side by side where `needs` and `weight` allow it
- [ ] The requirement says how they share slots, the memory limit and the terminal, so that the output of each stays readable
- [ ] A signal reaches all of them, and a failed member stops no other, as REQ-GROUP-FAILURE says
- [ ] The JSON and the plan say the same with one or several at a time

This starts and signals processes, so it gets `thermo-nuclear-review`.

Wait for the word of the operator.
