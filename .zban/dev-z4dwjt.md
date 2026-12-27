---
title: Publish npm packages with the program dev-npm
status: in-progress
type: feature
parent: dev-kxj5m7
created_at: 2026-12-27T13:00:42Z
---

Goal: a repository publishes its npm tarballs with `@convesoft/dev-npm` and needs no upload script of its own.

Items: ADR-NPM-EXTENSION, REQ-NPM-PUBLISH, REQ-NPM-PACKAGES.

The program runs where the right to publish is, so it needs `thermo-nuclear-review`.

- [ ] The program replaces `scripts/publish-npm.sh` and `scripts/check-npm.sh`, and `dev` publishes with it from its own checkout
- [ ] `scripts/pack-npm.sh` and `release.yml` pack, test and publish it with the other packages, in the version of `dev`
- [ ] The name exists on npm with its Trusted Publisher. This needs the login of the operator

berth and mara repeat most of this logic. They differ in how long they wait for npm to show a package: 5 and 30 minutes.
