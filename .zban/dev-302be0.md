---
title: Let the pnpm tests pass where pnpm is a shell script
status: todo
type: task
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T22:41:37Z
---

Goal: `dev checks` passes on a machine whose `pnpm` is a version manager, such as the one of Vite+.

The class `Real` in `dev/tests/test_npm_pack_pnpm.py` puts only pnpm, Git and tar on the PATH, to show that `dev npm pack` needs neither npm nor Node. There, `pnpm` is a shell script that calls `sed`, `dirname` and `uname`, so three tests fail with "sed: not found". They pass with the program `pnpm.native` that this script starts.

Workaround: a folder with a link named `pnpm` to that program, first on the PATH.

- [ ] The tests find a pnpm that is a program, or name what is wrong with the one on the PATH
