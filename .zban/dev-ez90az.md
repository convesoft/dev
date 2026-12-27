---
title: Create npm packages and their Trusted Publisher with dev npm init
status: draft
type: feature
parent: dev-a5z5we
blocked_by:
  - dev-wtgxh5
created_at: 2026-12-27T16:29:32Z
---

Goal: the operator sets up all packages of a repository with one command and a passkey. They are tired of the steps by hand, so this is the most wanted part.

- [ ] It finds the packages of the repository that npm does not have, and shows what it will do before it starts
- [ ] It logs in through the browser, creates each missing package, and lets the workflow and environment of the repository publish it
- [ ] It checks the result, can be run again after a stop, and says that npm drops an unused permission after two days
- [ ] It never asks for a password or a code itself

Find out first, in the documentation of npm: how often npm asks for the passkey, and whether `npm stage publish` makes the placeholder version unnecessary. A guide of a third party says so since October 2026.

This needs npm also with `client = "pnpm"`: `npm trust` exists, and no such command was found in pnpm 12.21.

The names come from the same settings as for `pack` (dev-7jxs8q): each `[[extension.npm.package]]` and its platform packages. So agree on those keys before `init` is built. For ripple these are three packages, and npm has none of them yet.
