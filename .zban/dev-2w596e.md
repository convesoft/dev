---
title: Publish a version with dev release publish
status: todo
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-py6ste
created_at: 2026-12-27T10:35:37Z
---

Goal: `dev release publish` tags, publishes and finishes a release, and running it again finishes one that stopped.

Items: REQ-RELEASE-PUBLISH, REQ-RELEASE-RESUME, REQ-RELEASE-TAG-COMMIT, REQ-RELEASE-ARGUMENTS, REQ-RELEASE-DRY-RUN, ADR-TAG-FIRST. Needs `thermo-nuclear-review`.

- [ ] Refuse uncommitted changes and a commit that is not on the default branch
- [ ] Skip the version 0.0.0 and a finished release
- [ ] Create the tag, run `publish`, then create the GitHub release through `gh`
- [ ] Test each point where it can stop, with a fake `gh`
