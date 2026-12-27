---
title: Package dev for npm
status: done
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-5ddb6k
  - dev-zjhbqc
created_at: 2026-12-27T10:35:37Z
closed_at: 2026-12-27T12:48:27Z
---

Goal: `npm install -g` installs `dev` on x86-64 and ARM64.

Follow how zban and berth ship a native program: one package per platform, one that picks it, and Trusted Publishing. The first publish of a new package can need the operator's login. Never ask for a password or a code in chat.

- [x] Pack the programs that CI tested, and try the packages in CI
- [x] Make the publish step safe to repeat

## Packaging (branch feat/npm)

`npm/dev.sh`, `scripts/pack-npm.sh`, `scripts/publish-npm.sh` and `docs/npm.mara.md` are done, and `dev/tests/test_npm.py` tests them. The workflow `release.yml` calls them.

The review of c5ccc9e found nine errors, fixed on this branch: the dist-tag of a lower version, a program for another processor or of another version, settings of npm in the environment, a platform package of another version, `CDPATH`, a published version without a checksum, a launcher path that starts with `-`, an overwritten variable, and an unchecked status in a test. `scripts/pack-npm.sh` now needs the file `VERSION` that `scripts/build.sh` writes, so an artifact of an earlier build cannot be packed.

Ruled out for the launcher: `process.execve` of Node. With it, `test_processes` fails in `test_closed_pipe_ends_the_command` and `test_ignored_signal_stays_ignored`, because Node changes the ignored signals before the program starts. It also needs Node 22.15.

## In the release workflow (branch chore/release-with-dev)

`release.yml` packs the programs of the same run once with `scripts/pack-release.sh`. On both platforms, it installs the packages without a network and runs `test_processes` through the installed command. The job that publishes takes the same files.

Proof: each shell step of `release.yml` ran locally with the artifacts of CI run 52099853410, except on ARM64. The first run of the workflow has to show that platform and the login of npm. This issue stays open until npm has the packages.

## Summary of Changes

npm has @convesoft/dev, @convesoft/dev-linux-x64 and @convesoft/dev-linux-arm64 at 0.3.0, published by release.yml through Trusted Publishing, with provenance.

Proof: release run 52109688900 passed, with the packages installed and tested on both platforms. An install from npm gives dev 0.3.0 on x86-64 and on ARM64.

For the next package: npm showed the version of a new package at once, but the package itself only some minutes later. scripts/check-npm.sh fails until then.
