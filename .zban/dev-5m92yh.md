---
title: Stop Git subprocesses on SIGQUIT during project discovery
status: todo
type: bug
priority: low
discovered_from: dev-k3yzw1
created_at: 2026-12-28T01:37:40Z
---

During project discovery (`dev.projects.discover` -> `dev.checkout.answer_with`), Git runs through Blood's `std.sys.run_bytes_batch` before `dev.process.watch()`. `run_bytes_batch` starts Git in a separate process group and guards `SIGHUP`, `SIGINT`, and `SIGTERM`, but not `SIGQUIT`.

Reproduction:
1. Run `dev-npm check` (or `dev-npm pack`) in a Git repository with a slow `git ls-files` on `PATH`.
2. Send `SIGQUIT` (Ctrl-\) to `dev-npm` while `git ls-files` is running.
3. `dev-npm` terminates immediately while the child `git` process continues running in its own process group.

Reported as a Low finding during `thermo-nuclear-review` of `e378def` (PR #86). Affects `dev/checkout.blood` callers before `dev.process.watch()`.
