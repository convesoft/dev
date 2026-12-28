---
title: Keep the Blood calls of dev checks apart
status: done
type: bug
priority: high
discovered_from: dev-az0j4k
created_at: 2026-12-28T00:31:11Z
closed_at: 2026-12-28T01:02:02Z
---

Goal: `dev checks` in this repository passes every time with a `dev` that runs steps side by side.

`check` and `test` both use the Blood compiler in one checkout. Since dev-az0j4k they run at the same time, and `check` then fails now and then with `error: source was superseded by a newer owner (pid ..., test)`: in 1 of 3 runs of `dev checks`, and in 1 of 13 rounds of a loop of `blood check` and `blood lint` beside `blood test`, with an edit before each round. CI calls the tasks one after another, so it does not show there.

`test` cannot need `check`, because `release.yml` calls named tests where Blood is not installed.

- [x] In `dev checks`, no two steps that call Blood overlap
- [x] `check --variant assumptions` still runs beside the others
- [x] `dev checks` passes repeatedly with a `dev` built from `main`

Ruled out: `blood --slot check`. Blood does not document what a slot separates, and the loop is too rarely wrong to prove it.

## Summary of Changes

In `dev checks`, the variant `after-check` of `test` needs `check`, so `dev` never runs the two at the same time. `dev test` itself needs nothing, as before.

Proof: `dev checks` passed 6 times out of 6 with a `dev` built from `main` at ac73210 and an edit before each round, 437 program tests each. The order of the lines shows that `test` started after `check`. Three rounds before the fix did not show the error, so the proof is the order, not the count. The independent review of a124522 found nothing.

Ruled out: a lock around each Blood call. It would keep the tests running after a failed `check`, but every script and `dev/tests/run.py` would need it. Accepted instead: a failed `check` skips the tests of `dev checks`.

Not covered, as before dev-az0j4k: `dev check` and `dev test` started separately at the same time in one checkout.
