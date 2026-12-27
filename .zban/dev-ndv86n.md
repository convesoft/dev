---
title: Add dev cargo for versions and crates
status: draft
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-j866ph
created_at: 2026-12-27T19:53:29Z
---

Goal: a Cargo repository releases with `dev` and has no scripts for that.

mara is the first user. It needs the version, and the crates only if it publishes them.

- [ ] A program `dev-cargo`, beside `dev-npm` and with the same rules: it uses the code of `dev`, and `dev` knows nothing about Cargo
- [ ] `version` prints the version, or writes the given one to `Cargo.toml` and `Cargo.lock`. It means the package or workspace of the folder where it runs, so that a project can have a version of its own (dev-ttdw0d)
- [ ] `publish` publishes the crates in the order of their dependencies and skips a version that is on the registry. It leaves out crates with `publish = false`
- [ ] Agree with the operator whether mara publishes crates at all. `mara` and `mara-engine` lack `publish = false`

Write the requirements when this starts.
