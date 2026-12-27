---
title: Rewrite dev-npm in Blood and leave more to the client
status: done
type: feature
parent: dev-a5z5we
blocked_by:
  - dev-32092k
created_at: 2026-12-27T16:29:32Z
closed_at: 2026-12-27T16:56:03Z
---

Goal: `dev npm` runs without Node of its own, and has less code that repeats what npm does.

- [x] A static program in Blood replaces `npm/dev-npm.mjs`, with the same behaviour and tests
- [x] It asks the registry with `npm view` or `pnpm view` and names the registry in the options, not with curl. Tried with npm 11.21: a wrong registry in `.npmrc` breaks a plain `npm view`, and not one with `--registry` and the registry of the scope
- [x] It reads `package.json` in a tarball with `tar`, not with its own code
- [x] `client = "pnpm"` publishes with pnpm

Known: pnpm 12.30 is a native program. `pnpm publish FILE --dry-run` and `pnpm view` work without Node. Some projects report that npm refuses the Trusted Publishing of pnpm 12, and others use it, so try it for real.

The program then needs one package for each platform. `pack` makes them.

## Summary of Changes

The Blood package `npm/` is the static program `dev-npm`, and `npm/dev-npm.mjs` is gone. It uses `dev.process` to run programs and `dev.config` to find `dev.toml`. The scripts and workflows build and pack six packages with one launcher.

Proof on 2026-12-27:

- `dev test`: 388 tests in the source, all passed. `dev check` and `dev check --variant assumptions` pass. The comparison with the base shows no lost check.
- `scripts/build.sh` in Ubuntu 24.04 makes both static programs, and `test_npm` and `test_processes` pass with them (51 tests). On x86-64 only, so ARM64 is left to CI.
- The old and the new program print the same for a dry run of a higher, a lower and a published version, a wrong version, and `check`, against the real registry with npm 11.21.
- The static program works on Alpine with npm 10.9 and the tar of BusyBox (dry run).
- pnpm 12.30: a dry run against the real registry. Its options also published to a registry on the same machine, with the same bytes. Trusted Publishing with pnpm is untried.

Rejected:

- A question for one version only: npm uses the code E404 for a missing package and a missing version, and the dist-tags are needed too. So the first question is about the package. The review changed this, as the last paragraph says.
- pnpm before version 12: it hands `view` to npm and passes on the registry of a scope in a form that npm ignores.
- Validating all of `dev.toml`: a pinned `dev-npm` can be older than the file.
- `--ignore-zeros` for tar: BusyBox does not have it.
- A clock in the program that a test can switch: the Blood tests replace the services `Machine` and `std.sys.Clock` instead.

After two reviews, the program changed in these ways. Each question to npm gets an empty cache folder, because npm 10, 11 and 12 answer from an old cache with success while the registry is down. `/dev/null` as the cache makes npm fail, and pnpm 12 needs no such folder. The program asks for one version or one dist-tag, not for all of them, so a package without the dist-tag `latest` can be published and checked. It also reads the lists that npm 12 answers with, accepts names such as `@me/-tool`, and ignores mistakes in the settings of other extensions. Proof: the built program ran with npm 10.9, 11.21 and 12.2 and pnpm 12.31 against a registry on the same machine, without any other network. It published, moved no tag to a lower version, and stopped after four tries when the registry failed. A dry run against the real registry with the tarballs of 0.4.0 also works with all four.
