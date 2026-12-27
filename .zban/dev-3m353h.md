---
title: Connect dev-cargo to release version and publish tasks
status: todo
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-j866ph
  - dev-ndv86n
discovered_from: dev-ndv86n
created_at: 2026-12-27T22:34:44Z
---

Goal: use `dev-cargo` automatically from `dev.toml` once `dev-j866ph` lands `version = { extension = "cargo" }` and `extension = "cargo"` in tasks.

- [ ] Verify `version = { extension = "cargo" }` calls `dev-cargo version` and `dev-cargo version VERSION`
- [ ] Verify `[task.publish]` with `extension = "cargo"` calls `dev-cargo publish` (and `--dry-run` during `dev release publish --dry-run`)
