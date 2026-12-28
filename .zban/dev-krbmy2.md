---
title: Polish dev-cargo init partial-failure messaging
status: todo
type: task
discovered_from: dev-ndv86n
created_at: 2026-12-28T01:06:12Z
---

Two low non-blocking wording findings from the thermo-nuclear review of PR #87 (head `a58e98a`):

1. `cargo/init.blood:802`: When placeholder creation hits HTTP 429 on one crate (e.g. `init-b`) and another existing crate (`init-a`) hits an ambiguous POST 503 followed by reconciliation 429 or stale empty reads, `init` prints unconditional rerun advice for the rate-limited crate before failing with the settings-first warning for `init-a`. Consolidate the instructions so checking `https://crates.io/crates/<name>/settings` first takes precedence.
2. `cargo/init.blood:811`: When `init-a` connects successfully while `init-b` hits the placeholder creation rate limit, `init` prints the token-revocation reminder (`Revoke your temporary crates.io API token...`) before telling the user to rerun after the cooldown. Defer token-revocation guidance until the whole workspace finishes.

Reproduction: run `dev-cargo init` against a local registry stub where `init-b` returns HTTP 429 on `cargo publish` while `init-a` either succeeds (finding 2) or commits on POST and returns HTTP 503 followed by 429/stale GETs (finding 1).
