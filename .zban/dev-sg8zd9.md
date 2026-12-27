---
title: Try pnpm with Trusted Publishing for dev npm
status: draft
type: task
parent: dev-a5z5we
discovered_from: dev-wtgxh5
created_at: 2026-12-27T16:55:55Z
---

With `client = "pnpm"`, `dev-npm` publishes with pnpm 12. A dry run against npm and a real upload to a registry on the same machine worked on 2026-12-27. A real publish with Trusted Publishing is untried. Some projects report that npm refuses that of pnpm 12.

- [ ] Publish a prerelease from a workflow with `client = "pnpm"` and Trusted Publishing, and note the result in `docs/npm.mara.md` and `npm/package/README.md`
