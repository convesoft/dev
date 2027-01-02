---
title: Run Blood tests again when files outside the packages change
status: done
type: bug
parent: dev-rrybxw
discovered_from: dev-dp5cbn
created_at: 2027-01-02T12:08:52Z
closed_at: 2027-01-02T12:09:46Z
---

With reuse on by default, `dev test` through dev-blood reported `reused pass` after a file outside the workspace members, or a variable such as APP_MODE, changed what a test reads. A reviewer of PR 130 reproduced both at 73a26d0.

- [x] Decline `test` in the helper and keep reuse for `check`.
- [x] Cover it with the real compiler.

## Summary of Changes

The helper declines every `test`, and its argument parser and settings for tests are gone. `check` still reuses passes. `dev checks` passed 824 tests. The new test with the real compiler fails on the extension of 9a84c0a with a false `reused pass`. Ruled out: declaring the whole checkout as input, because variables and files outside it would still be missed. dev-dgbh7m tracks safe reuse of tests.
