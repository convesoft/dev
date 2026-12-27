---
title: Make the repository public
status: todo
type: task
parent: dev-kxj5m7
blocked_by:
  - dev-zjhbqc
created_at: 2026-12-27T10:35:37Z
---

Goal: anyone can download and read `dev`, and nothing private becomes public with it.

The operator approved the change. It cannot be undone, so the check comes first. A questionable finding goes to the operator before anything changes.

- [ ] Search every commit, branch, tag, issue file, pull request, comment, workflow log and release file for secrets, private paths, client names and other personal data
- [ ] Change the visibility
- [ ] Replace the text and commands of the README that assume private access
