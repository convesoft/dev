---
title: Disambiguate Cargo.lock dependency strings when bumping to an existing registry version
status: todo
type: bug
priority: low
discovered_from: dev-ndv86n
created_at: 2026-12-27T23:30:47Z
---

Goal: prevent duplicate bare `"name version"` entries in `Cargo.lock` when a local workspace crate shares a name with a registry crate and is bumped to the exact version already present from the registry.

Reproduction: create a workspace with a local crate `itoa 0.1.0` and a consumer depending on both local `itoa 0.1.0` and registry `itoa 1.0.18`. Run `dev-cargo version 1.0.18`. `Cargo.lock` ends up with two bare `"itoa 1.0.18"` dependency strings instead of adding the registry source suffix, and `cargo check --locked --offline` fails.
