---
title: Take over what the CI of mara and zban has and dev lacks
status: done
type: task
created_at: 2026-12-27T16:10:25Z
closed_at: 2026-12-27T16:42:49Z
---

Goal: the three repositories of the operator work alike where that helps, and an outage at GitHub fails the CI less often.

Compared on 2026-12-27. The GitHub settings already match: squash only, through a pull request with the required checks, auto-merge, deleted branches, read-only tokens, and an approval by the operator before publishing.

- [x] A pull request template, as both have
- [x] A lint of `.github/workflows/` with pinned actionlint and shellcheck, as `scripts/lint-workflows.sh` in zban. `dev check` runs it, or CI does
- [x] CI keeps the grammars that `mara code add` downloads, as in zban. The download has failed with 503 before
- [x] `SECURITY.md`, as in mara

Not taken over: the split into several jobs. One job for each processor takes about 2 minutes, and `ci` stays the only required check. The actions stay pinned to commits, which mara and zban do not do.

The operator gave the word to start on 2026-12-27.

## Summary of Changes

- `scripts/lint-workflows.sh` lints the workflows with actionlint 1.7.12, and their `run` scripts, `scripts/*.sh` and `npm/*.sh` with shellcheck 0.12.0. Both have checksums for x86-64 and ARM64. `dev check` runs it last, so CI does too. The archives stay in `~/.cache/dev-lint`, and each run checks them again. `curl` is in the doctor list.
- `ci.yml` keeps `~/.cache/mara` and `~/.cache/dev-lint` between runs. The jobs of `release.yml` that pack and publish do not use this cache. The release does call `ci.yml`, but only the checks use these files, and both have pinned checksums.
- `.github/pull_request_template.md` and `SECURITY.md`.

The lint found nothing to fix in the workflows and scripts.

Proof:

- `dev check`, `dev check --variant assumptions` and `dev test` pass: 367 tests in the source, 0 not run, 0 without a pass.
- In a copy of the repository with `matrix.runer` in `ci.yml`, `dev check` fails with status 1 and names the line. So do an unknown job key, an unquoted variable in a `run` script and one in a shell script.
- Without a network, the lint and `mara code add` pass from the cache. A damaged archive or grammar is fetched again. A wrong pinned checksum stops the lint.

Ruled out:

- A variant of its own for the lint: it takes 0.1 s with the cache.
- The lint as the first step of `scripts/check.sh`: `test_scripts_run_in_their_own_repository` expects `blood` to be the first program.
- GitHub's private vulnerability reporting: it is off in this repository on 2026-12-27, and mara does not use it either. `SECURITY.md` asks for a private contact, as in mara. If the operator turns it on, `SECURITY.md` should link to it.
