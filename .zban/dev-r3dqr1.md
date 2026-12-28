---
title: Format --project=<name> when a project name starts with a hyphen
status: todo
type: bug
priority: low
discovered_from: dev-z44d4r
created_at: 2026-12-28T01:57:27Z
---

In `dev/call.blood` (unknown-flag suggestion) and `dev/help.blood` (`call_for`), project names starting with `-` are formatted as `--project -web` instead of `--project=-web`, which exits 2 when replayed.

Reproduction:
```sh
mkdir -- -web
printf 'format = 1\n[task]\ntest = "echo web"\n' > ./-web/dev.toml
dev test --project=-web --plan --json --bad
```
Suggested `dev test --project -web --plan --json -- --bad` exits 2, while `dev test --project=-web --plan --json -- --bad` succeeds. Task execution itself works.
