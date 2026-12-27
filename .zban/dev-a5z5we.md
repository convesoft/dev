---
title: Set up, pack, publish and verify npm packages with dev npm
status: draft
type: epic
created_at: 2026-12-27T16:29:32Z
---

Goal: a repository publishes a program or a library to npm without a script of its own, and a new package needs no steps by hand.

Agreed with the operator on 2026-12-27, in this order: the settings and the rewrite, `init`, `pack`, `verify`. The operator discusses more before anything is built, so wait for their word.

- One extension serves npm and pnpm. The packages are the same, and only the client that uploads them differs. npm is the default.
- `dev` itself still knows nothing about npm.
- Changes to what publishes need `thermo-nuclear-review`.
