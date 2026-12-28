---
title: Select affected projects with --changed, affected_by and --base
status: done
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-z44d4r
created_at: 2026-12-27T22:57:03Z
closed_at: 2026-12-28T01:59:39Z
---

Goal: run tasks only in projects affected by changes since a base commit.

Items: REQ-PROJECT-NEEDS, REQ-AFFECTED-CHANGES, REQ-AFFECTED-BASE, REQ-AFFECTED-PROJECTS, ADR-AFFECTED-BY, RISK-MISSING-DEPENDENCY.

- [x] affected_by glob patterns in project dev.toml (relative to repo root; refused at root)
- [x] Changed-file detection from Git working tree vs base commit (committed, staged, unstaged, untracked, submodules at any depth, unreadable dirs, ignoring Git-ignored files)
- [x] --changed and --base <revision> flags on task calls and --plan
- [x] Keep projects by changed folder (including nested projects), affected_by match, transitive cross-project needs (excluding root), or unclaimed file; print reason for each kept project
- [x] Root tasks run on any change; without any change, run nothing, say so and succeed

Proof:
- `dev check`: ok (0 lint findings)
- `dev check --variant assumptions`: valid (0 errors, 0 warnings)
- `blood test`: 189 passed, 0 failed
- `dev test test_changed test_plan test_project_run test_projects test_publish test_release`: 96/96 passed (10/10 in `test_changed`, 26/26 in `test_publish`)

Tried/ruled-out:
- Passed `--no-renames` to `git diff --name-only` so moving a file between projects records both the source and destination paths.
- Modeled changed submodules (both dirty files inside submodules and bumped/uninitialized gitlinks) and unreadable directories using `Changes.dirs` + `dev.glob.matches_subtree` so `affected_by` globs targeting descendants (e.g. `server/lib/**`, `server/cache/**`) are never silently skipped.
- Filtered stderr in `differs` by `warning: ` under `LC_ALL=C` so `GIT_TRACE=1` does not create false positives.
- Applied the no-partial-command refusal rule to `--base` / `--changed` usage errors in `dev/call.blood`.
