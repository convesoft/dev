---
title: Start a clean public repository
status: todo
type: task
parent: dev-kxj5m7
blocked_by:
  - dev-zjhbqc
created_at: 2026-12-27T10:35:37Z
---

Goal: anyone can download and read `dev`, and nothing private becomes public with it.

Two independent checks found no secret. They did find details in the first pull request that do not belong in public, and GitHub keeps those. So the operator decided on 2026-12-27 to start a new repository under the same name. The old one stays as a private copy, and only the operator deletes it.

The history starts with the sources of 0.2.0 and 0.2.1, followed by one commit for each change since then, so that the notes of 0.3.0 name them. Pull requests up to #38 and commit IDs in older issues belong to the old repository. The names of models and skills in AGENTS.md stay, because the public projects of the operator show the same.

- [x] Search every commit, branch, tag, issue file, pull request, comment, workflow log and release file for secrets, private paths, client names and other personal data
- [ ] Merge the open work on ARM64, npm and `dev release` first
- [ ] Keep a complete copy of the old repository on the operator's machine
- [ ] Take the names of machines and private repositories out of the files
- [ ] Rename the old repository, create the new one, and check its content before it becomes public
- [ ] Set up the ruleset of `main`, the merge settings and secret scanning again
- [ ] Publish 0.2.0 and 0.2.1 again with the same files
- [ ] Replace the text and commands of the README that assume private access
- [ ] Point the checkouts on the three machines to the new history
- [ ] Check that the old repository is private and archived under its new name
