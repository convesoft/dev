---
title: Release 0.3.0
status: in-progress
type: task
parent: dev-kxj5m7
blocked_by:
  - dev-50f3y5
  - dev-2w596e
  - dev-gjdwwx
created_at: 2026-12-27T10:35:37Z
---

Goal: `dev` 0.3.0 is on GitHub and npm for x86-64 and ARM64, released with its own commands.

- [x] Replace the release workflow with `dev release publish`
- [ ] Get the operator's yes before publishing
- [ ] Install it on the three machines of the operator

## Release workflow (branch chore/release-with-dev)

`README.md` has the steps of a release, and `AGENTS.md` those that npm and GitHub need once before the first one.

Proof: the shell steps of `release.yml` ran locally with a bare remote, the fake `gh` and `ssh` of the tests and a fake npm. A complete release passed. So did a rerun after npm refused a package and one after GitHub failed at the last request. A tag on another commit stopped the dry run. The dry run of the real npm passed without a login.

Decided: while npm lacks a package, a real run stops in its first job, before any tag. A dry run only warns. On another branch than `main`, a dry run leaves out `dev release publish --dry-run`, which refuses commits that are not merged.
