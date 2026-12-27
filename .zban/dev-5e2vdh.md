---
title: Run mara without Nx
status: draft
type: task
blocked_by:
  - dev-az0j4k
  - dev-922h16
created_at: 2026-12-27T17:04:09Z
---

Goal: `dev.toml` of mara calls `cargo`, `tsc`, `oxlint` and `vitest` itself, and mara no longer has Nx and nx-rust.

The operator asked for this plan on 2026-12-27. It needs their word to start, and a thread in mara. It changes ADR-NX-WHERE-IT-COMPILES, which keeps Nx in mara until mara moves to Blood.

## What Nx does there

Checked against `main` of mara on 2026-12-27:

| Job | Without Nx |
| --- | --- |
| Order: Soufflé, the WebAssembly module, the browser files and the Node addon before the tests | `needs` |
| Checks side by side | dev-az0j4k. Each takes a slot, or none if it is `light` |
| Tests, lint, format and types | Direct commands. mara is one Cargo workspace, so it needs no `[project.*]` |
| Cache | Not replaced. CI runs its tests without it and does not keep it between runs. A local repeat without a change gets slower |
| Tests that a change affects | cargo-affected, called directly |
| Choice of the CI jobs, with `nx affected` | A script in mara |
| Release | `dev release`, in dev-922h16 |

## Selecting tests

A variant `affected` of `test` runs `cargo affected run`, with the options that mara needs (dev-yw30x7). By itself it selects by coverage and applies the path rules, which `Cargo.toml` of mara already has in its format. It runs every test without usable coverage, or after a change of `Cargo.lock`, a `Cargo.toml` or the compiler.

- [ ] A path rule runs every test for files that coverage cannot see, such as fixtures and templates. Without a rule, such a change selects no test
- [ ] `scripts/refresh-coverage-baseline.sh` and the nightly workflow collect with cargo-affected itself, and decide when `--diff` is enough. nx-rust also leaves the dependencies out of the instrumentation, which about halved the time of a collection in another repository. Measure whether mara needs that
- [ ] Before the switch, both ways select tests for about 20 past changes. Each test that only nx-rust selects has an explanation
- [ ] CI on `main` still runs every test

Not replaced: nx-rust also compares the version of Node and nextest and `TMPDIR` with those of the collection. The operator does not need that. They do not change which code a test runs, and the full run on `main` finds a test that they break.

No work for mara: it has no macro crate and no `.cargo/config.toml`, and its only `build.rs` is in the generated `workspace-hack`.

## Also

- [ ] nx-rust writes one JUnit file for each crate. `scripts/test-evidence.mjs`, CI and the documentation read those, so they change to the report of nextest
- [ ] Doctests run with `cargo test --doc`
- [ ] The lists of cache inputs in `nx.json` and the manifests go away
- [ ] The documents of mara and ADR-NX-WHERE-IT-COMPILES here describe the new way

Selection saves little on a developer machine: mara documents 28 to 88 seconds with it and 60 to 80 for all tests. CI is where it counts.

## Later

- ripple replaces cargo-affected when it is released. That changes the command, the rules and the scripts for collecting, and nothing in `dev`.
- ripple also uses Nx and nx-rust. After both have left, the operator decides whether nx-rust goes on.
