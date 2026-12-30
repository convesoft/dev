---
title: Let minimal-PATH npm tests pass when npm is a bash wrapper
status: todo
type: bug
priority: low
discovered_from: dev-4f2s7g
created_at: 2026-12-30T22:30:51Z
---

In `dev/tests/test_npm_projects.py`, `test_single_root_dev_toml_works_without_git_executable` (line 371) and `test_gitignored_dev_toml_is_ignored_by_publish_and_named_check` (line 443) build a minimal `PATH` containing only `("tar", "gzip", "npm", "node", "sh")` (without `bash`).

When `npm` on the host `PATH` is mise's `#!/usr/bin/env bash` reshim wrapper (`~/.local/share/mise/installs/node/lts/bin/npm`), running `dev-npm` with that minimal `PATH` fails with `env: 'bash': No such file or directory`.

- [ ] Allow `test_npm_projects.py` minimal-`PATH` tests to pass when `npm` on `PATH` is a `bash` wrapper script (e.g., include `bash` or resolve the underlying `npm-cli.js`) without hiding missing `git`.
