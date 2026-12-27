---
title: Pin 0.4.1-rc.2 and check the packages without their names
status: todo
type: task
parent: dev-a5z5we
discovered_from: dev-cfxsm0
created_at: 2026-12-27T19:14:27Z
---

Do this after 0.4.1-rc.2 is on npm and before 0.4.1. The pinned programs make the packages of the next release, so 0.4.1 then gets the full text for a blocked install script.

- [ ] `.github/tools` pins `@convesoft/dev` and `@convesoft/dev-npm` 0.4.1-rc.2
- [ ] The job `start` of `release.yml` runs `dev npm check` without names
- [ ] A dry run of `release.yml` passes
