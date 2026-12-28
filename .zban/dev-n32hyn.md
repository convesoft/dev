---
title: Fix stale 0.5.0 docs and dev-npm publish --dry-run pack advice
status: todo
type: bug
created_at: 2026-12-28T05:54:46Z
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
