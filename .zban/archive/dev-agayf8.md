---
title: Check with Mara that every linked test ran and passed
status: done
type: task
parent: dev-xkd8qa
created_at: 2026-12-27T00:21:53Z
closed_at: 2026-12-27T00:27:45Z
---

Goal: an accepted requirement counts as checked only if its linked tests really ran and passed.

Mara 0.4.1-rc.4 finds the names of Blood tests and reads the report of `blood test --json`. Before, Mara saw only the `@mara` markers in Blood files. A test that the runner never finds would still have satisfied its requirement.

## Tasks

- [x] Index Blood and Python files with a grammar, and use Mara 0.4.1-rc.4 in CI
- [x] Bring `.mara/rules/` up to date with the lean template
- [x] Let `scripts/test.sh` write reports of the Blood tests and of the tests with the program
- [x] Fail when a linked test did not run or did not pass
- [x] Run the tests that need Berth in CI too, where they are skipped today
- [x] Update the Commands, Verification and sharp edges in `AGENTS.md`
- [x] Trace the consequential requirements to their checks (govern-verification, adopt)

## Done when

- [x] A linked test that the runner does not find, or that is skipped, makes the check fail

## Summary of Changes

- `scripts/test.sh` writes `reports/blood.json` and `reports/program.xml`. `scripts/check-results.py` gives both to Mara and fails when a test in the source, linked or not, has no pass.
- CI installs Berth 0.1.0 with a pinned checksum, so the queue tests run there. It fetches the pinned grammars.
- `AGENTS.md` names the reports and has a section Verification.

## Proof

- Full run: 119 tests in the source (25 Blood, 94 with the program), 0 without a pass. The same in a clean clone with an empty grammar cache.
- Controls: without the case `test_help` in the report the check fails with `not_run`, with a skipped one it fails with `skipped`.
- Compared with the base, no item, relation or link to code is lost (97, 91 and 171 in both). The view `verification-changes` cannot compare them, because the scan settings changed.
- Each accepted requirement has a check, and each accepted decision that names an enforcement has one.

## Tried and ruled out

- pytest instead of unittest: it needs one more tool, and the tests need a process each. The report in its form takes 20 lines.
- The gate `tests-passed` for each contract: it reads the same results as `test-execution`, which covers the tests without a contract too.
