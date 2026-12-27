---
title: Plan the next release with dev release plan
status: todo
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-vqw84p
created_at: 2026-12-27T10:35:37Z
---

Goal: `dev release plan` shows the next version, the notes and every command, and changes nothing.

Items: REQ-RELEASE-PLAN, REQ-RELEASE-OVERRIDE, ADR-RELEASE-FACTS. The decisions are in the epic. Settle the open details in docs/releases.mara.md before writing code, such as the first version of a repository without a tag.

- [ ] Complete the requirements
- [ ] Read `[release]` in dev.toml
- [ ] Compute the version and the notes, also with `--version`, `--pre` and `--json`
