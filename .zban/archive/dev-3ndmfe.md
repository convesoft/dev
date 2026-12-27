---
title: Ship the docs in the npm package and say where they are
status: done
type: feature
created_at: 2026-12-27T16:10:25Z
closed_at: 2026-12-27T16:44:12Z
---

Goal: a skill can send an agent to the documentation of the installed version, not to a web page of another one.

`@convesoft/dev` holds only its README. mara and zban ship `docs/` in their main package. The operator asked for the same on 2026-12-27.

- [x] `@convesoft/dev` holds `docs/`, and packing fails if a page is missing
- [x] `dev --help` names the folder of the installed docs. A skill cannot name one path, because npm, mise and others install to different places. Without the docs, such as for the program from GitHub, it names the web page of that version
- [x] The launcher passes no new variable to the commands that `dev` runs, or `dev` finds the folder without one
- [x] `docs/npm.mara.md` no longer says that this repository publishes with the program from its checkout. Since #15 it uses the installed one

The operator gave the word to start on 2026-12-27.

## Summary of Changes

- `scripts/pack-npm.sh` puts `docs/` into `@convesoft/dev`, with a file `docs/VERSION` that holds what `dev --version` prints. It refuses a tarball that lacks a page.
- `dev --help` ends with the folder of these docs, or with the web page of the tag. `dev/docs.blood` looks for `docs` and `dev/docs` with the right `VERSION` in each folder above the program: first from its real path, then from `argv[0]`. The launcher did not change and sets no variable.
- New: REQ-HELP-DOCS, REQ-NPM-DOCS and ADR-DOCS-LOOKUP. `docs/npm.mara.md` now says that this repository publishes with the installed `dev-npm`.

Ruled out: a variable from the launcher, because every command that `dev` runs would see it, and the real path of the program alone, because pnpm keeps the two packages in separate folders.

Limits: if a package manager puts the platform package further up than `@convesoft/dev`, the help names the web page. A package that replaces the packing script must keep `docs/VERSION`.

Proof:

- `dev test`: 291 passed, 0 failed, 0 skipped, and 371 tests in the source, 0 without a pass. `dev check` and `dev check --variant assumptions` pass. The comparison with the merge base shows no lost check.
- Packed the program of this machine, with an object file in place of the ARM64 one, and installed the tarballs from a local registry with npm (global) and pnpm 12.30.1 (global and in a project), all in private folders. Each `dev --help` named an existing `docs` with `VERSION` `dev 0.4.0`. The program alone named `https://github.com/convesoft/dev/tree/v0.4.0/docs`.
- Not run here: `dev build`, because this machine has no musl. CI builds and tests the static program.
