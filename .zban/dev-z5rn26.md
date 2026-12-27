---
title: Take over what the CI of mara and zban has and dev lacks
status: draft
type: task
created_at: 2026-12-27T16:10:25Z
---

Goal: the three repositories of the operator work alike where that helps, and an outage at GitHub fails the CI less often.

Compared on 2026-12-27. The GitHub settings already match: squash only, through a pull request with the required checks, auto-merge, deleted branches, read-only tokens, and an approval by the operator before publishing.

- [ ] A pull request template, as both have
- [ ] A lint of `.github/workflows/` with pinned actionlint and shellcheck, as `scripts/lint-workflows.sh` in zban. `dev check` runs it, or CI does
- [ ] CI keeps the grammars that `mara code add` downloads, as in zban. The download has failed with 503 before
- [ ] `SECURITY.md`, as in mara

Not taken over: the split into several jobs. One job for each processor takes about 2 minutes, and `ci` stays the only required check. The actions stay pinned to commits, which mara and zban do not do.

The operator discusses more before anything is built, so wait for their word.
