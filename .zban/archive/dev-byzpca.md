---
title: Register the first commands with set-up-project-commands and add CI
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-56nbfg
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-27T00:05:25Z
---

Goal: every later change is checked by the same commands locally and in CI.

Follow the `set-up-project-commands` skill. It writes `t3.json` and the Commands section of `AGENTS.md`.

## Tasks

- [x] Register `test`, `check` and `check:assumptions` (`zban check`, Mara schema and project validation)
- [x] Add a CI workflow that runs them on pull requests and on `main`, with Blood 0.0.24 and a checksum on the download
- [x] Register the workflow files for `@mara` markers in `.mara/config.toml` if they enforce an item
- [x] Replace "No commands exist yet" in `AGENTS.md`
- [x] Ask the operator about branch protection for `main`

## Done when

- [x] Each registered command has run once from a clean checkout, with its duration in `AGENTS.md`
- [x] CI passes on the pull request, and a deliberately failing test makes it fail

## Result

- `t3.json`, `AGENTS.md` and CI name the same three commands. CI checks the SHA-256 of the Blood download.
- The workflow enforces no Mara item, so `.mara/config.toml` needs no entry for it.
- Proof from a new clone of `18c3531`: `check:assumptions` passed in 0.8 s, `check` in 0.7 s and `test` in 16 s on another machine, which was busy. CI passed on the pull request.
- A failing test fails CI, as one run of a later pull request shows.
- The operator approved the branch protection of zban for `main`: changes only through squash-merged pull requests with a passing `ci` job, no force-push and no deletion. It is applied after this pull request merges.
