---
title: Bound the local task cache without interrupting readers
status: todo
type: task
parent: dev-rrybxw
blocked_by:
  - dev-7rvfjb
created_at: 2027-01-01T20:45:37Z
---

Remove obsolete entries and incomplete writes without affecting active readers or other clones. A removed result becomes a normal miss. Keep cleanup independent of compiler caches.

Propose REQ-CACHE-RETENTION. Set the retention policy and its limits before implementation.

- [ ] Wait for dev-7rvfjb. Work in `dev/cache*.blood` and cache lifecycle tests.
- [ ] Make cleanup safe when a worktree exits during a read or a write. Explain the chosen limit and eviction order.
- [ ] **Unit.** Add `test_cache_retention` cases for shared outputs, active restores, interrupted writes, and concurrent cleanup. Use a small fixture budget.
- [ ] **Live.** Run `dev test test_cache_retention`. Exceed the fixture budget, finish active restores, and inspect retained bytes. An evicted task runs again and a retained one restores.
- [ ] **Work count.** Measure bytes before and after cleanup. After readers exit, retained data fits the chosen budget with zero deletions outside this cache.
