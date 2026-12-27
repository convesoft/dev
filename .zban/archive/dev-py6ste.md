---
title: Write the planned version with dev release apply
status: done
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-pqyb5n
created_at: 2026-12-27T10:35:37Z
closed_at: 2026-12-27T10:50:38Z
---

Goal: `dev release apply` writes the version that `dev release plan` shows, ready for a release pull request that the caller opens.

Items: REQ-RELEASE-APPLY, REQ-RELEASE-DRY-RUN, ADR-RELEASE-REVIEW.

- [x] Run `set_version` with the planned version, or print it with `--dry-run`

## Summary of Changes

- `dev release apply` plans with the code of `dev release plan`, runs `set_version` through the runner of all steps, and compares what `read_version` prints afterwards. `--dry-run` prints these steps.
- `publish --dry-run` is now REQ-RELEASE-PUBLISH-DRY-RUN, a draft. REQ-RELEASE-NEVER also stays a draft, because it covers `publish`.
- REQ-RELEASE-HISTORY and REQ-RELEASE-OVERRIDE are accepted, because tests now prove them for both commands.
- Proof: `scripts/check.sh`, `scripts/check-assumptions.sh` and `scripts/test.sh` pass. On a copy of this repository, `apply` changed only the version in `dev/help.blood`.
