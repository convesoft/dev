---
title: Call an extension as a subcommand
status: in-progress
type: feature
parent: dev-kxj5m7
related:
  - dev-z4dwjt
created_at: 2026-12-27T13:12:50Z
---

Goal: `dev npm publish 1.2.3 dist/npm` runs the program `dev-npm` with the words after `npm`, as Git and Cargo do. `dev` still knows nothing about npm.

Items: REQ-EXTENSION, ADR-EXTENSION, REQ-RUN-TASK.

This starts a program, so it needs `thermo-nuclear-review`.

- [ ] A name that is no command, reserved name or declared task starts `dev-NAME` from PATH with the same bytes
- [ ] It works outside a repository, and starts nothing if `dev.toml` is invalid
- [ ] `dev --help` and the README name extensions
