---
title: Check a published version with dev npm verify
status: draft
type: feature
parent: dev-a5z5we
blocked_by:
  - dev-wtgxh5
created_at: 2026-12-27T16:29:32Z
---

Goal: a release fails visibly if what npm hands out does not work.

mara and zban each do this in their own way, and `dev` does not do it.

- [ ] It installs the version from npm into a new folder, starts the program and compares the version it prints
- [ ] The releases of `dev` and zban use it

A package without a command, such as ripple or nx-rust, has no program to start by name. There it installs the package and checks its version and that Node can load it.
