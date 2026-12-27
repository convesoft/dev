---
title: Build a release that runs without Blood
status: done
type: feature
priority: high
parent: dev-1e4ee0
created_at: 2026-12-27T08:09:36Z
closed_at: 2026-12-27T08:44:09Z
---

Goal: a machine or a CI job installs `dev` by downloading one file.

The operator agreed on 2026-12-27: a GitHub release now, npm with version 0.3, Linux on x86-64 only. The repository stays private for now, so a download needs `gh` or a token.

## Facts

- A binary from `scripts/install.sh` on the development machine needs glibc 2.42. A static one for `x86_64-unknown-linux-musl` has 1.1 MB, needs no libc and passed all program tests.
- Version 0.3 replaces the workflow with `dev release publish`. Keep it short.

## Tasks

- [x] Let CI test the static binary that a release ships
- [x] Add a workflow, started by hand from `main`, that builds, tests and attaches the binary with its checksum. It is a dry run unless asked otherwise
- [x] Build the same static binary in `scripts/install.sh`, or say why not
- [x] Describe the download in `README.md`
- [x] Add the licence notice of musl to the release
- [x] Ask the operator before the release of 0.2.0

## Decided

- `scripts/install.sh` keeps building for the machine it runs on. It needs no musl, and a release is the way to install elsewhere.
- CI builds the program of a release, runs every test with it and keeps it. The release workflow calls CI and publishes that same file.
- The build asks for plain x86-64, because Blood uses newer instructions by default.

Proof: `scripts/build.sh dist` and `DEV=dist/dev scripts/test.sh`, 143 tests in the source, 0 without a pass.

## Summary of Changes

The operator approved the release of 0.2.0. The workflow published https://github.com/convesoft/dev/releases/tag/v0.2.0 from 323c87e, the commit that it tested.

Proof: the command in `README.md` installed it on the development machine, the checksum matched, and `dev checks` passed all 182 tests with it.
