---
title: Rewrite dev-npm in Blood and leave more to the client
status: draft
type: feature
parent: dev-a5z5we
blocked_by:
  - dev-32092k
created_at: 2026-12-27T16:29:32Z
---

Goal: `dev npm` runs without Node of its own, and has less code that repeats what npm does.

- [ ] A static program in Blood replaces `npm/dev-npm.mjs`, with the same behaviour and tests
- [ ] It asks the registry with `npm view` or `pnpm view` and names the registry in the options, not with curl. Tried with npm 11.21: a wrong registry in `.npmrc` breaks a plain `npm view`, and not one with `--registry` and the registry of the scope
- [ ] It reads `package.json` in a tarball with `tar`, not with its own code
- [ ] `client = "pnpm"` publishes with pnpm

Known: pnpm 12.30 is a native program. `pnpm publish FILE --dry-run` and `pnpm view` work without Node. Some projects report that npm refuses the Trusted Publishing of pnpm 12, and others use it, so try it for real.

The program then needs one package for each platform. `pack` makes them.
