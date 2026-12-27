---
title: Ship the docs in the npm package and say where they are
status: draft
type: feature
created_at: 2026-12-27T16:10:25Z
---

Goal: a skill can send an agent to the documentation of the installed version, not to a web page of another one.

`@convesoft/dev` holds only its README. mara and zban ship `docs/` in their main package. The operator asked for the same on 2026-12-27.

- [ ] `@convesoft/dev` holds `docs/`, and packing fails if a page is missing
- [ ] `dev --help` names the folder of the installed docs. A skill cannot name one path, because npm, mise and others install to different places. Without the docs, such as for the program from GitHub, it names the web page of that version
- [ ] The launcher passes no new variable to the commands that `dev` runs, or `dev` finds the folder without one
- [ ] `docs/npm.mara.md` no longer says that this repository publishes with the program from its checkout. Since #15 it uses the installed one

The operator discusses more before anything is built, so wait for their word.
