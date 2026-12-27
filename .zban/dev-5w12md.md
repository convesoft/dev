---
title: Release zban with dev instead of Nx
status: in-progress
type: task
parent: dev-kxj5m7
blocked_by:
  - dev-z4dwjt
created_at: 2026-12-27T12:52:03Z
---

Goal: a release of zban goes through `dev release`, and Nx is gone from zban.

The operator agreed to this plan on 2026-12-27, also that stable versions go to `latest`. Other work goes on in zban, so it starts only when the operator says that zban is free. That is after `zb-ry54d2` there, which removes Rust and edits the same workflow, scripts and documents. It gets a thread of its own in zban.

## What changes in zban

- [ ] `dev.toml` gets `[release]`: the tag `v{version}`, `scripts/version.mjs` to read and write the version, a call of `@convesoft/dev-npm` in `publish`, and the four archives with `SHA256SUMS` as assets. `scripts/version.mjs` can write a version already, but not from the command line.
- [ ] `@convesoft/dev-npm` takes over the npm part of `release.yml`, so zban needs no script for it.
- [ ] `release.yml` keeps the builds, tests and smoke tests. The job `publish` runs `dev release publish` instead of npm, Nx and `gh release upload`. The job `dry-run` runs it with `--dry-run` on `main`, and leaves it out on `release/*`, because `dev` refuses commits that are not merged.
- [ ] `scripts/prepare-release.sh` no longer refuses a version that has a tag or is on npm. `dev` checks that, and a stopped release must be able to go on.
- [ ] The version decides the dist-tag: a prerelease goes to `next`, and a stable version to `latest`. The input `dist_tag` goes away.
- [ ] `nx.json`, `scripts/nx-version-actions.mjs`, the package `nx` and the Nx lines in `.gitignore`, `.berth.toml` and `pnpm-workspace.yaml` go away. `@convesoft/dev` comes in with a pinned version.
- [ ] ADR-NPM-DISTRIBUTION, README.md and AGENTS.md describe the new way.

## What stays

The file `release.yml` and the environment `npm`, which the Trusted Publishers of the five packages name. So npm needs no login. The approval of the operator, the archive names and the packages stay too.

## What is different for the operator

- The tag comes before npm, not after it. If npm fails, the same command goes on.
- The notes also list tests, chores and documentation, under "Other Changes". Nx hid them.

## Tried

`dev` 0.3.0 with this section in a scratch clone of zban at 22dbdf9: `plan --pre rc` gives 2.0.0-rc.3 with the 16 commits since rc.2, and `plan` gives 2.0.0 with those since 1.0.0.

## Done when

- [ ] A dry run on `main` passes, and the next release of zban went through `dev release publish`

Started on 2026-12-27 in a thread of its own in zban, after `zb-ry54d2` was done there. Beyond the plan above, zban also drops `.berth.toml`, and its CI runs an installed, cached `dev`.
