---
title: Check a published version with dev npm verify
status: done
type: feature
parent: dev-a5z5we
blocked_by:
  - dev-wtgxh5
created_at: 2026-12-27T16:29:32Z
closed_at: 2026-12-27T17:41:39Z
---

Goal: a release fails visibly if what npm hands out does not work.

mara and zban each do this in their own way, and `dev` does not do it.

- [x] It installs the version from npm into a new folder, starts the program and compares the version it prints
- [x] The releases of `dev` use it. zban needs its own plan and thread for this, so its half is a follow-up there

A package without a command, such as ripple or nx-rust, has no program to start by name. There it installs the package and checks its version and that Node can load it.

## Summary of Changes

`dev npm verify VERSION [NAME...]` installs each package from npm into a new project with an empty cache, checks its version, and starts its commands with `--version`. Node imports a package without a command. The job `verify` of `release.yml` runs it on both processors after publishing, with the program of the same release. `dev.process.run` got a time limit for it.

Follow-up: the release of zban. It needs a plan and a thread of its own in that repository, so nothing is filed or changed there.

Proof on 2026-12-27:

- `dev check`, `dev check --variant assumptions` and `dev test` pass (477 tests in the source, none skipped).
- The tests use the real npm and pnpm against a registry on the same machine: a wrong version in the package and in the output, a command that fails, one that is silent, a package without a command or an entry point, a broken install script, a refusal, a late version, a late optional dependency, and signals while a command and while an installation runs. The settings of the user there name another registry, a login and `ignore-scripts`. They pass with npm 10.9.11, 11.21.3 and 12.2.3, and the test of pnpm with 12.1.0, 12.30.1 and 12.31.0.
- The end of a program that hangs is a real process with a short limit. The wait of 30 minutes uses a clock of its own.
- Against the real registry, only reading: `@convesoft/dev@0.4.0` and `@convesoft/dev-npm@0.4.0` pass with npm 10, 11 and 12 and pnpm 12.1.0 and 12.31.0. Version 99.0.0 is waited for with both clients, and SIGTERM removes the folder.
- Untried: the job in a real release, and ARM64.

Rejected:

- One `npm install` with scripts: npm 10 then runs those of every dependency, and `--allow-scripts` is refused in a project. `npm rebuild NAME@VERSION` runs only those of one package, and npm 12 reads `allowScripts` in `package.json`.
- Another `HOME` or `XDG_CONFIG_HOME` for the clients: the shims of version managers find npm and pnpm through them. So a pnpm that does not know `PNPM_CONFIG_HOME`, such as 12.1, can still send a login that `pnpm login` saved.
- The program `timeout`: it moves the command to another process group, and its status 124 can also come from the command.
- A setting for the limits, only for tests.
- Asking only for the package itself: a client leaves out an optional platform package that npm does not show yet, without a word. So the program also waits for dependencies on exactly the same version.
