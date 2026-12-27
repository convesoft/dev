---
title: Set up, pack, publish and verify npm packages with dev npm
status: done
type: epic
created_at: 2026-12-27T16:29:32Z
closed_at: 2026-12-27T20:12:50Z
---

Goal: a repository publishes a program or a library to npm without a script of its own, and a new package needs no steps by hand.

Agreed with the operator on 2026-12-27, in this order: the settings and the rewrite, `init`, `pack`, `verify`. The operator gave the word to start on 2026-12-27.

- One extension serves npm and pnpm. The packages are the same, and only the client that uploads them differs. npm is the default.
- `dev` itself still knows nothing about npm.
- Changes to what publishes need `thermo-nuclear-review`.

## Summary of Changes

`dev npm` has settings in `dev.toml`, `init`, `pack`, `publish`, `check` and `verify`, in a static program without Node. This repository packs, publishes and checks itself with it, and uses `dev setup`. `dev` and `dev-npm` start without a launcher.

Proof: 0.4.1 is on npm and GitHub. The release run https://github.com/convesoft/dev/actions/runs/52163298072 installed and started it from npm on x86-64 and ARM64. Updates from 0.4.0 to 0.4.1-rc.2 worked with npm 11 and 12, pnpm and mise in empty folders.

Moved out: dev-sg8zd9, a real publish through pnpm with Trusted Publishing.
