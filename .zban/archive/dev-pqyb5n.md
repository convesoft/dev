---
title: Plan the next release with dev release plan
status: done
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-vqw84p
created_at: 2026-12-27T10:35:37Z
closed_at: 2026-12-27T10:49:12Z
---

Goal: `dev release plan` shows the next version, the notes and every command, and changes nothing.

Items: REQ-RELEASE-PLAN, REQ-RELEASE-OVERRIDE, ADR-RELEASE-FACTS. The decisions are in the epic. Settle the open details in docs/releases.mara.md before writing code, such as the first version of a repository without a tag.

- [x] Complete the requirements
- [x] Read `[release]` in dev.toml
- [x] Compute the version and the notes, also with `--version`, `--pre` and `--json`

## Summary of Changes

- `[release]` is read and validated. `dev.version` and `dev.notes` compute the version and the notes without Git, `dev.history` asks Git, and `dev.release` builds the steps of `apply` and `publish` as ordinary steps of a plan.
- Semantic versions come from the package `semver` of Blood instead of code of our own.
- REQ-RELEASE-HISTORY, -OVERRIDE and -NEVER stay drafts, because they also cover `apply` or `publish`.
- Tried and dropped: finding tags of lost objects with `git for-each-ref --format=%(objecttype)`. Git 2.56.1 crashes there, and with `--merged` it leaves such tags out without a word. `git rev-list --no-walk` names them.
- Proof: `scripts/check.sh`, `scripts/check-assumptions.sh` and `scripts/test.sh` pass. Replayed on copies, the plan gives the released versions of dev 0.2.0 and 0.2.1 and of zban 0.1.0, 1.0.0 and 2.0.0-rc.1. zban 1.0.0-rc.1 needs `--version`, because a breaking change below 1.0.0 raises the middle number.
