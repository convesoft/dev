---
title: Bound the local task cache without interrupting readers
status: done
type: task
parent: dev-rrybxw
blocked_by:
  - dev-7rvfjb
created_at: 2027-01-01T20:45:37Z
closed_at: 2027-01-02T12:44:38Z
---

Remove obsolete entries and incomplete writes without affecting active readers or other clones. A removed result becomes a normal miss. Keep cleanup independent of compiler caches.

Propose REQ-CACHE-RETENTION. Set the retention policy and its limits before implementation.

- [x] Wait for dev-7rvfjb. Work in `dev/cache*.blood` and cache lifecycle tests.
- [x] Make cleanup safe when a worktree exits during a read or a write. Explain the chosen limit and eviction order.
- [x] **Unit.** Add `test_cache_retention` cases for shared outputs, active restores, interrupted writes, and concurrent cleanup. Use a small fixture budget.
- [x] **Live.** Run `dev test test_cache_retention`. Exceed the fixture budget, finish active restores, and inspect retained bytes. An evicted task runs again and a retained one restores.
- [x] **Work count.** Measure bytes before and after cleanup. After readers exit, retained data fits the chosen budget with zero deletions outside this cache.

## Summary of Changes

The cache of a clone keeps to 2 GiB. Above that, the longest unused results go first, and a copy stays while another result needs it. Once a day of use, results unused for 30 days, damaged records and leftovers of interrupted calls go too. Nothing younger than ten minutes goes. A reuse writes its record again, which renews its time.

There is no lock: an open copy stays readable after its removal, and a copy that is gone makes the task run, which restores it. The limit has no setting yet. `test_cache_retention` exceeds the real limit with sparse files. With 5000 records, a reused check took 10.0 ms instead of 6.8 ms, and 22 ms with the daily look.

Also closed two remarks of the review of #132: an unusual umask could hide a running call from others, and marking an ended call could leave an empty entry.

At f8641cf, a reviewer reproduced six faults, all fixed with tests: a removal during a restore changed the metadata of the open copy and ended the restore; impossible times and sizes ended `dev` with status 101; a long group removed the copies of its own steps before it stored their records; a failed removal still counted as free space and took the copies; a wrong clock stopped the daily look; and a dead entry without write permission prevented every pass. Loose copies now stay for a day instead of ten minutes, because a group can take that long.
