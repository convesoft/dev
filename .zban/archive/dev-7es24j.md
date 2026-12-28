---
title: Note Corepack cache preparation requirement for pnpm 12 in docs/npm.mara.md
status: done
type: task
priority: low
discovered_from: dev-285864
created_at: 2026-12-28T02:49:36Z
closed_at: 2026-12-28T04:15:50Z
---

Low finding from `thermo-nuclear-review` of PR #95 (`0fca7f39e4eb11449eb1125c427bdcd738c897ed`, thread `thread:delegated-task:command%3Amcp%3A26da06b6-39cc-42d7-b95a-69a085402786%3Adelegate-task%3Areview-dev-285864-0fca7f3`).

`docs/npm.mara.md:64` currently says "Corepack older than 0.34.5 cannot launch pnpm 12". In practice, compatibility depends on which Corepack version prepared the cached pnpm 12 entry:

Reproduction (with pnpm 12.31.0 and `COREPACK_ENABLE_NETWORK=0`):
- Prepare/install pnpm 12.31.0 using Corepack 0.34.4, then upgrade to Corepack 0.34.5 reusing the same `COREPACK_HOME` cache: `dev-npm pack` still fails looking for `bin/pnpm.cjs` until the cached entry is replaced.
- Run Corepack 0.34.4 against a `COREPACK_HOME` cache prepared by Corepack 0.34.5: `dev-npm pack` succeeds.

Refine `docs/npm.mara.md:64` to note that Corepack 0.34.5 is the minimum for a fresh pnpm 12 installation and that a cache entry prepared by an older Corepack may need replacement.

## Summary of Changes

docs/npm.mara.md names the minimum for a new installation and the stale cache entry. The behavior is the one that the review reproduced; it was not tried again.
