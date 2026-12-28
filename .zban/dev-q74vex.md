---
title: Support [patch.<git-url>] and index URL keys in dev-cargo version
status: todo
type: bug
priority: low
discovered_from: dev-ndv86n
created_at: 2026-12-27T23:30:47Z
---

Goal: update workspace-patched git dependencies and `[patch."https://github.com/rust-lang/crates.io-index"]` entries when bumping versions.

Reproduction: declare a workspace member patched under `[patch."https://example.com/repo.git"]` (with a consumer using `git = "https://example.com/repo.git", version = "=0.1.0"`) or under `[patch."https://github.com/rust-lang/crates.io-index"]`. Run `dev-cargo version 0.2.0`. The consumer keeps `=0.1.0` and Cargo fails resolution.
