---
title: Rollback of Cargo extension during failed multi-source apply narrows partial dependency ranges
status: todo
type: bug
priority: low
discovered_from: dev-j866ph
created_at: 2026-12-28T01:53:34Z
---

When [release].version lists { extension = "cargo" } followed by a second source that fails during dev release apply, dev rolls back Cargo by running dev-cargo version <old>. If a workspace Cargo.toml had a partial path-dependency range such as version = "1.2" at crate version 1.2.3, bumping to 1.2.4 and rolling back to 1.2.3 leaves the range at "1.2.3" instead of "1.2". Reproduction: workspace crate at 1.2.3 with internal path dep version = "1.2", paired with { extension = "npm" } and a malformed package-lock.json; run dev release apply --version 1.2.4.
