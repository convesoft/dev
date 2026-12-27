---
title: Support adapters
status: draft
type: feature
priority: deferred
created_at: 2026-12-26T21:57:15Z
---

Build this only when it is needed.

Trigger: two repositories need the same workaround script.

Items: REQ-ADAPTER-PROTOCOL, ADR-ADAPTERS.

## npm as a case

The operator decided on 2026-12-27 that 0.3.0 keeps `scripts/pack-npm.sh` and `scripts/publish-npm.sh`, and that npm support is decided here later.

zban and berth also ship a native program as several npm packages, each with scripts of its own. Compare the three when zban moves its releases to `dev`. What they share: one package for each platform and a main one, the main one last, a repeat that skips what npm already has, and a dist-tag that never moves to a lower version.

Decided on 2026-12-27: npm publishing becomes the separate program `dev-npm` behind `publish` (ADR-NPM-EXTENSION). It needs no protocol, so this issue stays open for the first case that does.
