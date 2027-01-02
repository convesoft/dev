---
title: Hide the whole login of a remote that has two @ signs
status: todo
type: bug
priority: low
discovered_from: dev-c96h2g
created_at: 2027-01-02T16:20:25Z
---

A login such as `user@corp.com@host:org/repo.git` is only partly removed from the messages of `dev merge`. `hidden` in dev/merge_remote.blood splits at the first `@` of the host part and should split at the last. Also cover that a signal before setup does not start `dev cleanup`.

- [ ] Split at the last `@` before the path.
- [ ] Add both cases to test_merge_publish.
