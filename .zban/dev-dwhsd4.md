---
title: Queue any command with dev exec
status: todo
type: feature
parent: dev-hk4ag9
blocked_by:
  - dev-6ccztx
created_at: 2026-12-27T13:15:23Z
---

Goal: a one-off heavy command, or one in a repository without `dev.toml`, waits in the queue like a task.

Items: REQ-EXEC, ADR-EXEC, REQ-RESERVED-NAMES.

`exec` becomes a reserved name, which breaks a repository with a task of that name. So it ships in 0.4.0 with the queue.
