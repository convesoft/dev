---
title: Fix the findings of the review of dev release publish
status: done
type: bug
priority: high
parent: dev-kxj5m7
discovered_from: dev-2w596e
created_at: 2026-12-27T11:24:13Z
closed_at: 2026-12-27T11:24:13Z
---

Goal: `dev release publish` never publishes another commit under a version, also if the checkout, the tag or GitHub changes while it runs.

An independent review of #37 found ten faults. Items: REQ-RELEASE-MERGED, REQ-RELEASE-TAG-COMMIT, REQ-RELEASE-RESUME, REQ-RELEASE-LATEST, REQ-RELEASE-ASSETS, REQ-RELEASE-REPOSITORY.

- [x] Fix them, each with a test that fails without the fix

## Summary of Changes

- The push names an ID, and the local tag always comes from the remote. `publish` runs only after both name the checked commit.
- Directly before the tag and before `publish`, the current commit and `git status` must be as checked.
- A 404 counts as "no release" only if the login can list the releases.
- A file whose name GitHub would change, or that cannot be read, stops the release before the tag. The comparison with wildcards is gone.
- "Latest" follows from the tags at the last request. An immutable release that lacks files asks for a new version.
- The check for a tag that blocks another one is shared with the plan. Upper and lower case in the address of a repository are the same.
- Also found: the commit is read before the version, and a link that leads nowhere or a directory that cannot be read no longer drops a file without a word.

Proof: `scripts/check.sh`, `scripts/check-assumptions.sh` and `berth -- scripts/test.sh` pass. Each fix was undone alone in a copy, and its test failed.

Declined: files marked `assume-unchanged` or `skip-worktree`, because the user told Git to ignore them. Someone who deletes a file from the draft while the release runs.

Limit: if two patterns in `assets` differ only in their directories, one file on GitHub fits both. This matters only for a release that another program showed.
