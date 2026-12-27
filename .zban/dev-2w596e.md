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

Items: REQ-RELEASE-PUBLISH, REQ-RELEASE-RESUME, REQ-RELEASE-TAG-COMMIT, REQ-RELEASE-ARGUMENTS, REQ-RELEASE-PUBLISH-DRY-RUN, REQ-RELEASE-NEVER, ADR-TAG-FIRST. Needs `thermo-nuclear-review`.

- [ ] Refuse uncommitted changes and a commit that is not on the default branch
- [ ] Skip the version 0.0.0 and a finished release
- [ ] Create the tag, run `publish`, then create the GitHub release through `gh`
- [ ] Test each point where it can stop, with a fake `gh`

## What plan and apply leave for publish

- `dev.release.publish_steps` makes the steps that the plan shows. Pass the full ID of the checked commit as `Target.commit`, where the plan passes `HEAD`. Leave out the steps that are done already.
- Skipping the `tag` step on resume needs its place in `after` of the next step adjusted.
- `gh` expands the patterns of `assets` itself, and reads `#` in a file name as the start of a label. Check before the tag that each pattern finds a file.
- The notes are one argument. Linux accepts 128 KiB for one, and GitHub 125000 characters, so longer notes need a limit or `--notes-file`.
- After the tag exists, `dev.release.plan` finds nothing to release. So `publish` has to start from the manifest version, and its notes must ignore the tag of that version.
- `git push` can still ask for a password. `dev.history` sets `GIT_TERMINAL_PROMPT` and BatchMode of SSH for its own calls only.
