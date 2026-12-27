---
title: Read four rare command lines right in the agent hook
status: todo
type: bug
priority: low
discovered_from: dev-rpw628
created_at: 2026-12-27T17:23:38Z
---

## Goal

The agent hook reads four rare command lines or tasks wrong. The review of pull request 27 at d7707fc found them and rated each as minor: `dev exec` still runs the command.

The first three use `refuse = ["make"]` and `[task.build] run = "make"`.

- [ ] `env -C link bash -c 'cd .. && make'`, where `link` is a symbolic link: the hook follows `..` as text, but the new shell starts in the target of the link. The command should run.
- [ ] `for i in 1 2 3; do cd sub && test -f Makefile && break; cd ..; done; make`: the hook ignores `break`, so it takes the wrong directory. The directory should be unknown after such a loop. `continue`, `return` and `exit` need the same look.
- [ ] `env -a make printf hello`: `-a` of GNU `env` takes a value, so this runs `printf`. The command should run.
- [ ] `args = ["{args}"]` in a task, or `{args}` in `[setup]`: `dev` passes that text on as it is, so the hook should not name such a call.

Each fix needs a case in `dev/shell_tests.blood` or `dev/tests/test_guard.py`.
