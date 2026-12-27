---
title: Start a clean public repository
status: done
type: task
parent: dev-kxj5m7
blocked_by:
  - dev-zjhbqc
created_at: 2026-12-27T10:35:37Z
closed_at: 2026-12-27T12:12:05Z
---

Goal: anyone can download and read `dev`, and nothing private becomes public with it.

Two independent checks found no secret. They did find details in the first pull request that do not belong in public, and GitHub keeps those. So the operator decided on 2026-12-27 to start a new repository under the same name. The old one stays as a private copy, and only the operator deletes it.

The history starts with the sources of 0.2.0 and 0.2.1, followed by one commit for each change since then, so that the notes of 0.3.0 name them. Pull requests up to #38 and commit IDs in older issues belong to the old repository. The names of models and skills in AGENTS.md stay, because the public projects of the operator show the same.

- [x] Search every commit, branch, tag, issue file, pull request, comment, workflow log and release file for secrets, private paths, client names and other personal data
- [x] Merge the open work on ARM64, npm and `dev release` first
- [x] Keep a complete copy of the old repository on the operator's machine
- [x] Take the names of machines and private repositories out of the files
- [x] Rename the old repository, create the new one, and check its content before it becomes public
- [x] Set up the ruleset of `main`, the merge settings and secret scanning again
- [x] Publish 0.2.0 and 0.2.1 again with the same files
- [x] Replace the text and commands of the README that assume private access
- [x] Point the checkouts on the three machines to the new history
- [x] Check that the old repository is private and archived under its new name

## Summary of Changes

convesoft/dev is public since 2026-12-27, with a new history of 14 commits. The old repository is convesoft/dev-old, private and archived, and a complete copy is on the operator's machine.

Proof: the code of main and of both tags is the same as before, only issue notes changed. A search of every version of every file and an independent check found no secret. One note still names the repository of the skills, which the operator accepted. CI run 52105807256 passed on both platforms. 0.2.0 and 0.2.1 have the same files as before. main has its ruleset, secret scanning and push protection are on, and every workflow of an outside contributor needs an approval. The environment release accepts only main and needs the approval of the operator.

Tried and left: a history of three commits. The notes of 0.3.0 come from the commits, so they would have had one line. A pre-push hook in the checkouts refuses commits of the old history.
