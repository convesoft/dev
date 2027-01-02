---
title: Skip blood tests in dev-blood when their extra inputs are known
status: todo
type: feature
parent: dev-rrybxw
discovered_from: dev-dp5cbn
created_at: 2027-01-02T12:08:52Z
---

dev-blood declines every `test`, because a Blood test can read any file or variable, and a pass could then hide a failure. Find a safe way to reuse test passes.

- [ ] Choose between a task that declares its extra files and variables itself, and an answer from Blood about which tests touch the machine.
- [ ] Show that an undeclared file or variable cannot lead to a stale pass.
