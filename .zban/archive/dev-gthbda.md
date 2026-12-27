---
title: Split the slow test of dev npm verify
status: done
type: bug
created_at: 2026-12-27T22:12:17Z
closed_at: 2026-12-27T22:13:00Z
---

On 2026-12-27, `test_every_failure_is_named` ended after its 60 seconds in CI for x86-64, at the sixth of its seven packages. The same code had passed on `main`. In the four runs before, the test needed at least 20 to 40 seconds.

- [x] Split it in two that check the same messages

## Summary of Changes

The test is now `test_every_failure_of_a_command_is_named` with four packages and `test_every_failure_of_an_installation_is_named` with four. All messages are still checked, and the limit of 60 seconds stays, because it finds a program that hangs.

`dev test`: all pass, none skipped. Ruled out: a higher limit, which only hides the time.
