---
title: "Version 0.3: release one version per repository, also on ARM and npm"
status: done
type: epic
blocked_by:
  - dev-1e4ee0
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-27T16:39:46Z
---

Goal: zban ships a release with `dev` and no longer has Nx. `dev` itself is public, runs on ARM64 and installs from GitHub or npm.

Items: REQ-RELEASE-PLAN, REQ-RELEASE-APPLY, REQ-RELEASE-OVERRIDE, REQ-RELEASE-PUBLISH, REQ-RELEASE-RESUME, REQ-RELEASE-TAG-COMMIT, REQ-RELEASE-ARGUMENTS, REQ-RELEASE-DRY-RUN, REQ-RELEASE-PUBLISH-DRY-RUN, ADR-RELEASE-FACTS, ADR-TAG-FIRST, ADR-RELEASE-REVIEW, ADR-RELEASE-OVERRIDE.

Changes to code that tags or publishes need `thermo-nuclear-review`.

## Decisions of the operator

- Below 1.0.0, a breaking change raises the middle number and everything else the last one. The caller can name a version.
- The manifest version `0.0.0` means "never release".
- CI builds and tests the files for other platforms. `dev` only publishes them.
- `dev` calls the `gh` program.
- The caller opens the release pull request, not `dev`.
- `publish` refuses uncommitted changes and a commit that is not on the default branch.
- There is no 0.2.2. ARM64 ships with 0.3.0.
- The repository becomes public under Apache-2.0 or MIT, like the operator's other projects.
- `dev` is also published on npm.
- Publishing 0.3.0 needs the operator's yes.

## Order

The Blood upgrade comes first. ARM64 and the licences follow side by side, then `plan`, `apply` and `publish`, one pull request each. zban moves to `dev release` after 0.3.0, with a plan that the operator agrees to and a thread in that project. nx-rust and mara follow after the queue (dev-922h16). berth does not move, because the queue replaces it.

## Summary of Changes

All 15 children are closed. zban released 2.0.0-rc.4 with `dev release publish` and has no Nx. `dev` is public, runs on ARM64 and installs from GitHub and npm.
