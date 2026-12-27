---
title: Package dev for npm
status: todo
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-5ddb6k
  - dev-zjhbqc
created_at: 2026-12-27T10:35:37Z
---

Goal: `npm install -g` installs `dev` on x86-64 and ARM64.

Follow how zban and berth ship a native program: one package per platform, one that picks it, and Trusted Publishing. The first publish of a new package can need the operator's login. Never ask for a password or a code in chat.

- [ ] Pack the programs that CI tested, and try the packages in CI
- [ ] Make the publish step safe to repeat
