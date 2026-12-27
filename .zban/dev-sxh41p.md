---
title: Select affected projects with --changed, affected_by and --base
status: todo
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-z44d4r
created_at: 2026-12-27T22:57:03Z
---

Goal: run tasks only in projects affected by changes since a base commit.

Items: REQ-AFFECTED-CHANGES, REQ-AFFECTED-BASE, REQ-AFFECTED-PROJECTS, ADR-AFFECTED-BY, RISK-MISSING-DEPENDENCY.

- [ ] affected_by glob patterns in project dev.toml (relative to repo root; refused at root)
- [ ] Changed-file detection from Git working tree vs base commit (committed, staged, unstaged, untracked, submodules, unreadable dirs, ignoring Git-ignored files)
- [ ] --changed and --base <revision> flags on task calls and --plan
- [ ] Keep projects by changed folder (including nested projects), affected_by match, transitive cross-project needs (excluding root), or unclaimed file; print reason for each kept project
- [ ] Root tasks run on any change; without any change, run nothing, say so and succeed
