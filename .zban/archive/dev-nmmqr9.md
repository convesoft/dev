---
title: Create the npm packages for the programs of dev-npm
status: done
type: task
parent: dev-a5z5we
discovered_from: dev-wtgxh5
created_at: 2026-12-27T16:55:55Z
closed_at: 2026-12-27T18:27:07Z
---

`@convesoft/dev-npm-linux-x64` and `@convesoft/dev-npm-linux-arm64` do not exist on npm yet. Until they do, the workflow `release.yml` refuses to publish. This needs the login of the operator. AGENTS.md says how.

- [x] Publish a placeholder of both and set their Trusted Publisher
- [x] `dev npm check` passes for all six packages

## Summary of Changes

The operator created both with `dev npm init` on 2026-12-27 (dev-ez90az). `dev-npm check` with the names of all six packages ended with 0 on the real registry.
