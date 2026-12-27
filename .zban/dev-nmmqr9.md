---
title: Create the npm packages for the programs of dev-npm
status: draft
type: task
parent: dev-a5z5we
discovered_from: dev-wtgxh5
created_at: 2026-12-27T16:55:55Z
---

`@convesoft/dev-npm-linux-x64` and `@convesoft/dev-npm-linux-arm64` do not exist on npm yet. Until they do, the workflow `release.yml` refuses to publish. This needs the login of the operator. AGENTS.md says how.

- [ ] Publish a placeholder of both and set their Trusted Publisher
- [ ] `dev npm check` passes for all six packages
