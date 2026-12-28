---
title: Tell terminals of different containers apart
status: todo
type: bug
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T21:56:12Z
---

Goal: with several steps, output goes where the caller sent it, also if the two outputs are terminals of different mounts of `devpts`.

`terminal_of` in `dev/output.blood` compares the number of the device. Each mount of `devpts` counts from 0, so two terminals can both be `/dev/pts/0`. `dev` then takes them for one and sends the standard output to standard error. A call with one step is not affected.

Reproduction:

1. Nest two environments, each with `bwrap --ro-bind / / --proc /proc --dev /dev --`. Open the first terminal in each with `os.openpty()` and set both slaves raw.
2. Pass the outer slave as standard output and the inner one as standard error.
3. Run a `light` task with `sh -c 'echo payload; echo warning >&2'`, and a task `true` that needs it.

Both lines arrive at the inner terminal, and none at the outer one.

An idea: compare the device of the file system too, except for `/dev/tty`.

- [ ] Add a test that fails now
- [ ] Fix it
