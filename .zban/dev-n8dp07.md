---
title: Forget the older pass when a fresh run fails
status: todo
type: feature
parent: dev-rrybxw
discovered_from: dev-71z2kc
created_at: 2027-01-02T14:44:53Z
---

A failed `dev verify --fresh` keeps the pass that an earlier run stored for the same inputs. So a later `dev verify` can report that pass, although the newest result is a failure.

The operator accepted `--fresh` without this on 2027-01-02, and the deletion as a follow-up. Extend REQ-VERIFY-FRESH and check REQ-CACHE-PASS.

- [ ] When a step under `--fresh` fails by itself, remove the record with the same key. A cancelled step removes nothing.
- [ ] If the record cannot be removed, say so and keep the exit status of the task.
- [ ] **Unit.** Extend `test_verify_cache`: a pass, a failed fresh run, then a normal run that runs the task. Also a cancelled fresh run, after which the pass is still reused.
