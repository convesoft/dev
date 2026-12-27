---
title: Fix the review findings of dev release plan
status: done
type: bug
parent: dev-kxj5m7
discovered_from: dev-pqyb5n
created_at: 2026-12-27T11:02:43Z
closed_at: 2026-12-27T11:02:43Z
---

Goal: `dev release plan` shows the right version, notes and commands in the cases that the independent review of PR #34 found.

Items: REQ-RELEASE-PLAN, REQ-RELEASE-NEXT, REQ-RELEASE-NEVER, REQ-RELEASE-NOTES, REQ-RELEASE-HISTORY.

- [x] Fix each finding, with a test that fails without the fix

## Summary of Changes

- History: a tag that names another object here than on the remote stops the plan, with what both name and the `git fetch` that helps. Every `git fetch` ends its options with `--`.
- Version: numbers above 64 bits, a prerelease of 0.0.0, and a tag such as `v1.1.0/old` beside `v1.1.0` are errors.
- Notes: a scope runs to its closing parenthesis. `BREAKING CHANGE:` counts at the start of any line of the body without indentation. A subject shows as written.
- Commands: the push names both references and ignores the push configuration.
- Tried and dropped: a backslash before `@name`, `:emoji:` and `$a$`. GitHub reads these after it removed the backslashes, as its Markdown API shows. An invisible character and a `<span>` work.
- Proof: `scripts/check.sh`, `scripts/check-assumptions.sh` and `scripts/test.sh` pass. The new tests fail with the old code, or with the one check removed.
