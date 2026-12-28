---
title: Handle literal newline in unreadable excluded directory warning
status: todo
type: bug
priority: low
discovered_from: dev-n0dnx5
created_at: 2026-12-27T23:44:24Z
---

Found during Codex thermo-nuclear-review of PR #84 (cb3ccd2).

In dev/projects.blood (check_unreadable), splitting git ls-files stderr by newline before matching 'warning: could not open directory' splits a warning for an unreadable directory whose name contains a literal newline (e.g. fixtures/broken\nline) under exclude = ["fixtures/**"], causing dev list to exit 2 instead of skipping the excluded warning.

Repro: mkdir -p $'fixtures/broken\nline', chmod 000 $'fixtures/broken\nline', set exclude = ["fixtures/**"] in dev.toml, run dev list.
