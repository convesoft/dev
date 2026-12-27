---
title: Publish npm packages with the program dev-npm
status: done
type: feature
parent: dev-kxj5m7
created_at: 2026-12-27T13:00:42Z
closed_at: 2026-12-27T14:05:56Z
---

Goal: a repository publishes its npm tarballs with `@convesoft/dev-npm` and needs no upload script of its own.

Items: ADR-NPM-EXTENSION, REQ-NPM-PUBLISH, REQ-NPM-PACKAGES.

The program runs where the right to publish is, so it needs `thermo-nuclear-review`.

- [x] The program replaces `scripts/publish-npm.sh` and `scripts/check-npm.sh`, and `dev` publishes with it from its own checkout
- [x] `scripts/pack-npm.sh` and `release.yml` pack, test and publish it with the other packages, in the version of `dev`
- [x] The name exists on npm with its Trusted Publisher. This needs the login of the operator

berth and mara repeat most of this logic. They differ in how long they wait for npm to show a package: 5 and 30 minutes.

## State on 2026-12-27

`npm/dev-npm.mjs` publishes and checks, and `scripts/pack-npm.sh` packs it as `@convesoft/dev-npm`. `scripts/npm.sh` stays, only for packing.

Proof: `scripts/test.sh` (232 program tests, 293 tests in the source, all passed), `scripts/check.sh`, `scripts/check-assumptions.sh`, and no lost check in `verification-changes` and `test-changes` against d3d3dce. Dry runs against the real registry, with settings of npm in a file that name another registry, scope and tag:

- The published tarballs of 0.3.0 are skipped. Tarballs of 0.3.0 with other content are refused before npm starts.
- Tarballs with stand-in programs: 0.3.1 gets `latest`, and 0.2.9 gets `old` where `latest` is higher.

Not proven here: the packages with the real static programs, the workflow `release.yml`, and an upload with Trusted Publishing.

Decided:

- The registry is asked with curl, not with `fetch` of Node. Node uses a proxy only since some versions and only when told to.
- Packages that do not need each other go up without a wait between them, so the longest wait is 30 minutes for each level of dependencies. `dev` has two levels, so the job may take 75 minutes.

Until `@convesoft/dev-npm` exists on npm, `release.yml` stops at its first job, or warns in a dry run.

## Summary of Changes

0.4.0-rc.1 was published on 2026-12-27 with `dev-npm` from the workflow `Release` (run 52118635768), with Trusted Publishing. All four packages have it under `next`, and `latest` of the three older ones stayed at 0.3.0. That proves what was open: the packages with the real programs, the workflow and the upload.
