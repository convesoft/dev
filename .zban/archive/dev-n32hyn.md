---
title: Fix stale 0.5.0 docs and dev-npm publish --dry-run pack advice
status: done
type: bug
created_at: 2026-12-28T05:54:46Z
closed_at: 2026-12-28T06:28:36Z
---

Address findings 3 and 4 from the 0.5.0-rc.1 combined-feature review, plus any other statements in `docs/` (excluding `docs/cargo.mara.md`), `README.md`, `npm/package/README.md`, and `AGENTS.md` that 0.5.0 made false:

1. `dev-npm publish --dry-run` (and version mismatch errors) before packing: keep the failure, and include a working pack command (such as `dev npm pack 1.0.2`, scoped with `DEV_PROJECT=""` when needed) and the folder to run it in. Document in `docs/releases.mara.md` that `dev release publish --dry-run` does not run pre-tag tasks, so files they make must exist first, and how to create them.
2. Fix stale docs from Finding 4 and full-docs audit:
   - `docs/command-line.mara.md`: remove `dev release plan <name>` from planned commands; update release command descriptions for `--project`/`--root`; fix working-directory statement for project tasks.
   - `docs/configuration.mara.md`: add `extension` to task keys table; update root/project `dev.toml` intro and `REQ-TASK-CWD`.
   - `docs/npm.mara.md` & `AGENTS.md`: update package count from six to nine (adding `@convesoft/dev-cargo` packages) and build/test/launcher references from two commands to three; update `REQ-NPM-PUBLISH` dry-run/version-mismatch advice; update `ADR-NPM-EXTENSION` single-release phrasing.
   - `README.md`: update Release step 3 and step 4 ("both commands" -> all three commands).
   - `npm/package/README.md`: include `dev-npm version [VERSION]` in command overview.
   - `docs/releases.mara.md`: fix `crates/engine` own-version example (and `packages/web` / `services/mail` snippets) so every example runs verbatim; fix `tag` and `read_version` intro sentence; add `latest`, root defaults, and project keys to `REQ-RELEASE-SECTION`; document both shapes of `dev release plan --json` in prose and `REQ-RELEASE-PLAN`; update `REQ-RELEASE-APPLY` for `version` sources; document pre-tag tasks and dry-run in prose and `REQ-RELEASE-PUBLISH-DRY-RUN`.

## Verification

- Landed in PR #107 (`https://github.com/convesoft/dev/pull/107`, squash-merged to `main` as `8a9d5f9`).
- Code changes in `npm/main.blood`, `npm/publish.blood`, `npm/tarball.blood` (`PackAdvice`, `PackIssue`, `format_pack_advice`, `read_tarballs_with_advice`, `publish_pack_advice`), tests in `dev/tests/test_npm.py` and `dev/tests/test_release_publish_tasks.py`, and documentation fixes across `docs/command-line.mara.md`, `docs/configuration.mara.md`, `docs/npm.mara.md`, `docs/releases.mara.md`, `README.md`, `npm/package/README.md`, and `AGENTS.md` (leaving `cargo/` and `docs/cargo.mara.md` untouched for the `dev-cargo` thread).
- Local verification on merged head `ab8e95a`:
  - `dev check`: passed (0 lint findings).
  - `dev check --variant assumptions`: passed (0 errors, 0 warnings).
  - `blood test`: 210/210 passed.
  - `DEV=$PWD/dist/dev dev test test_npm test_release_publish_tasks`: 39/39 passed.
  - Full `dev checks` (with native `pnpm` in `$TMPDIR`, per `dev-302be0`): 511/511 program tests + 210/210 Blood tests (721/721 source tests run and passed).
  - Executed changed doc examples verbatim in disposable `$TMPDIR` Git repos (4-file monorepo `dev doctor`, `dev release plan`, both shapes of `dev release plan --json`, `dev release apply --project crates/engine --dry-run`, `packages/web` verbatim `dev-npm pack`, `dev-npm version`).
  - Mara `verification-changes`, `test-changes`, and `tests-passed` gates on all affected requirements: passed.
- Independent `thermo-nuclear-review` (Codex `gpt-6.3-astra`, `high`) on exact merged head `ab8e95a1f6d551d2d5168fe80c118ba9a24af760` (thread `thread:delegated-task:command%3Amcp%3A7bbc1876-f96f-4e07-b44c-b4cd5519ba71%3Adelegate-task%3Areview-pr107-ab8e95a`): **ISSUES FOUND (3 Low, 0 Blocking/High/Medium)**. All 3 Low findings filed as follow-up issues with `--discovered-from dev-n32hyn`.
- CI on `ab8e95a`: 3/3 passed (`Test (linux-x86_64)`, `Test (linux-arm64)`, required check).

## Tried and ruled out

- Suggesting `dev npm pack` in `dev-npm`'s error message can be shadowed by a repository task named `[task.npm]` or fail when `dev-npm` is used standalone without `dev`; suggesting `dev-npm pack` directly works in both environments.
- Advising users to remove non-tarball files from `DIRECTORY` is unsafe when a caller passes `.` (the repository root) or another non-empty folder; directing users to pack into a dedicated directory (such as `dist/npm`) avoids any destructive advice.
