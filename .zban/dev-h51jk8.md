---
title: Respect lockfile resolution when rewriting [patch] dependencies in dev-cargo version
status: todo
type: bug
priority: low
discovered_from: dev-ndv86n
created_at: 2026-12-27T23:30:47Z
---

Goal: avoid rewriting a dependency whose version requirement matches a local `[patch]` crate when `Cargo.lock` actually resolved it to a newer registry version.

Reproduction: create a workspace with local `itoa 1.0.17` patched in `[patch.crates-io]`, and a consumer requiring `itoa = "1"` locked to registry `1.0.19`. Run `dev-cargo version 2.0.0`. `dev-cargo` rewrites the consumer to `2.0.0` while `Cargo.lock` still resolves registry `1.0.19`, causing `cargo metadata --locked --offline` to exit 101.
