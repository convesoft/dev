---
title: Write the planned version with dev release apply
status: todo
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-pqyb5n
created_at: 2026-12-27T10:35:37Z
---

Goal: `dev release apply` writes the version that `dev release plan` shows, ready for a release pull request that the caller opens.

Items: REQ-RELEASE-APPLY, REQ-RELEASE-DRY-RUN, ADR-RELEASE-REVIEW.

- [ ] Run `set_version` with the planned version, or print it with `--dry-run`
