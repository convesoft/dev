---
title: Test of a signal during the request to systemd fails when the log is still empty
status: done
type: bug
created_at: 2026-12-28T03:11:07Z
closed_at: 2026-12-28T03:11:07Z
---

## Goal

`test_command_does_not_start_after_a_signal_while_systemd_is_asked` passes no matter when the stand-in for `busctl` writes its line.

## Context

CI on `main` failed for b2c6f26 (run 52212222445, linux-x86_64) with `IndexError: list index out of range` at `self.asked()[0]`. The test waited until the log file existed. The shell makes that file before it writes the line, so a signal in between left it empty. `dev` is not at fault.

## Tasks

- [x] Wait for the whole line

## Summary of Changes

The test waits until the log ends with a line break.

Proof: `dev test test_command_does_not_start_after_a_signal_while_systemd_is_asked`. With a delay of 0.2 s between making the file and writing the line, the old wait failed for all three signals with the error of CI, and the new one passed. Without the delay, the new one passed 15 of 15 times. The delay is not committed.
