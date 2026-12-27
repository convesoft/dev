---
title: Publish a version with dev release publish
status: done
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-py6ste
created_at: 2026-12-27T10:35:37Z
closed_at: 2026-12-27T11:09:49Z
---

Goal: `dev release publish` tags, publishes and finishes a release, and running it again finishes one that stopped.

Items: REQ-RELEASE-PUBLISH, REQ-RELEASE-RESUME, REQ-RELEASE-TAG-COMMIT, REQ-RELEASE-ARGUMENTS, REQ-RELEASE-PUBLISH-DRY-RUN, REQ-RELEASE-NEVER, ADR-TAG-FIRST. Needs `thermo-nuclear-review`.

- [x] Refuse uncommitted changes and a commit that is not on the default branch
- [x] Skip the version 0.0.0 and a finished release
- [x] Create the tag, run `publish`, then create the GitHub release through `gh`
- [x] Test each point where it can stop, with a fake `gh`

## What plan and apply leave for publish

- `dev.release.publish_steps` makes the steps that the plan shows. Pass the full ID of the checked commit as `Target.commit`, where the plan passes `HEAD`. Leave out the steps that are done already.
- Skipping the `tag` step on resume needs its place in `after` of the next step adjusted.
- `gh` expands the patterns of `assets` itself, and reads `#` in a file name as the start of a label. Check before the tag that each pattern finds a file.
- The notes are one argument. Linux accepts 128 KiB for one, and GitHub 125000 characters, so longer notes need a limit or `--notes-file`.
- After the tag exists, `dev.release.plan` finds nothing to release. So `publish` has to start from the manifest version, and its notes must ignore the tag of that version.
- `git push` can still ask for a password. `dev.history` sets `GIT_TERMINAL_PROMPT` and BatchMode of SSH for its own calls only.

## Summary of Changes

`dev release publish` checks everything first, pushes the tag, runs `publish`, fills a draft on GitHub and shows it. A rerun on the same commit finishes a release that stopped. `dev` never forces, moves or deletes a tag, and deletes no release.

- `dev/publish.blood` holds the checks and the steps, `dev/github.blood` the calls of `gh api`, and `dev/assets.blood` the files. `dev/history.blood` asks the remote about branch and tag.
- New items: REQ-RELEASE-DRAFT, REQ-RELEASE-REPOSITORY, REQ-RELEASE-LATEST, REQ-RELEASE-ASSETS and ADR-RELEASE-DRAFT.
- `dev/tests/fake_remote.py` stands in for `gh` and `ssh` and can fail before and after each call. No test contacts GitHub.

Proof: `scripts/check.sh`, `scripts/check-assumptions.sh` and `berth -- scripts/test.sh` pass (204 passed, 0 skipped). `gh` 2.106.0 against a local HTTP server sent the expected requests for the lookup, the draft, an upload of a file named `a#b c`, and the last request.

Tried or ruled out:

- `gh release create`: a signal leaves a draft, and a lost answer to its last request makes it delete the release that it has just shown.
- `gh release view`, `upload` and `edit`: they find a draft by its tag, and two drafts can share one. `view` can report a failed lookup as a missing release.
- Continuing the draft of an earlier run: its files can come from another build, and that run can still be working.

Limits: a stopped run leaves a draft. Notes above 125000 characters or 128 KiB are refused. An SSH host alias does not count as GitHub. `dev` cannot check before the tag whether `gh` may write.
