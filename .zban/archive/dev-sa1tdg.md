---
title: Pin 0.4.1-rc.2 and check the packages without their names
status: done
type: task
parent: dev-a5z5we
discovered_from: dev-cfxsm0
created_at: 2026-12-27T19:14:27Z
closed_at: 2026-12-27T19:49:38Z
---

Do this after 0.4.1-rc.2 is on npm and before 0.4.1. The pinned programs make the packages of the next release, so 0.4.1 then gets the full text for a blocked install script.

- [x] `.github/tools` pins `@convesoft/dev` and `@convesoft/dev-npm` 0.4.1-rc.2
- [x] The job `start` of `release.yml` runs `dev npm check` without names
- The dry run of `release.yml` belongs to the version change of 0.4.1. With the version 0.4.1-rc.2 it must fail, because npm has that version with other content.

## Summary of Changes

`.github/tools` pins 0.4.1-rc.2, `release.yml` checks the packages without names, and the README command for mise has `allow_low_downloads=true`.

Proof: `dev check`, `dev check --variant assumptions` and `dev test` with the published 0.4.1-rc.2 (365 passed, 0 not run), `dev npm check` and `dev npm verify 0.4.1-rc.2` against npm, and updates from 0.4.0 with npm, pnpm and mise in empty folders.
