---
title: Check the latest main tip and report the last green revision
status: todo
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-rfjyyn
created_at: 2027-01-01T20:45:38Z
---

Finish the active full run and then check the newest tip, even after failure. Recover missed or cancelled runs on a schedule. Report the tested ID, current tip, and last green ID. Pending, missing, or cancelled jobs leave the revision unverified unless a required job failed.

Propose REQ-CI-LATEST and REQ-CI-GREEN. Preserve REQ-RELEASE-TAG-COMMIT.

- [ ] Wait for dev-rfjyyn. Work in `.github/workflows/ci.yml`, workflow helpers and tests.
- [ ] Show the tested revision, current tip, and last green revision separately. A red result must leave the fix path available.
- [ ] **Unit.** Add `test_ci_latest` for overlapping pushes, completion races, an older success, a red tip, cancellation, duplicate triggers, and a release requesting a specific commit. Do not coalesce release verification away.
- [ ] **Live.** Run `dev test test_ci_latest` and `dev check`. In a disposable workflow, hold X, push Y and Z, and finish X. Observe Z next. Repeat with X failing. A fix can still enter the queue and no release consumes another revision’s artifacts.
- [ ] **Work count.** For the three pushes, compare with three full runs. Expect two completed full runs, zero duplicate starts for an active tip, and at most one scheduled recovery per missed tip.
