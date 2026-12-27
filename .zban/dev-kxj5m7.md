---
title: "Version 0.3: release one version per repository"
status: draft
type: epic
priority: deferred
blocked_by:
  - dev-1e4ee0
created_at: 2026-12-26T21:57:15Z
---

Goal: zban ships a release with `dev` and no longer has Nx. Then berth, nx-rust and mara release with it.

Items: REQ-RELEASE-PLAN, REQ-RELEASE-APPLY, REQ-RELEASE-OVERRIDE, REQ-RELEASE-PUBLISH, REQ-RELEASE-RESUME, REQ-RELEASE-TAG-COMMIT, REQ-RELEASE-ARGUMENTS, REQ-RELEASE-DRY-RUN, ADR-RELEASE-FACTS, ADR-TAG-FIRST, ADR-RELEASE-REVIEW, ADR-RELEASE-OVERRIDE.

Split this issue when the operator starts the version. Changes to code that tags or publishes need `thermo-nuclear-review`.

## Open questions

- How do commits change a version below 1.0.0, and what is the first version without a tag?
- How does `publish` recognize a manifest version that nobody wants to release, such as zban's private `0.0.0` in `package.json`?
- Where do files built on other platforms come from? zban and berth build theirs in separate CI jobs before publishing.
- Does `dev` call the `gh` program or the GitHub API?
- Does `dev` open the release pull request, or does the caller? The draft requires the pull request but not who opens it.
- What does `publish` do with uncommitted changes, or outside the default branch?
- The introduction of the draft replaced Berth before Nx, but its roadmap removes Nx from zban here and Berth in 0.4. This plan follows the roadmap.
