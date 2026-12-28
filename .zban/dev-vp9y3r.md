---
title: Keep the Blood calls of dev checks apart
status: in-progress
type: bug
priority: high
discovered_from: dev-az0j4k
created_at: 2026-12-28T00:31:11Z
---

Goal: `dev checks` in this repository passes every time with a `dev` that runs steps side by side.

`check` and `test` both use the Blood compiler in one checkout. Since dev-az0j4k they run at the same time, and `check` then fails now and then with `error: source was superseded by a newer owner (pid ..., test)`: in 1 of 3 runs of `dev checks`, and in 1 of 13 rounds of a loop of `blood check` and `blood lint` beside `blood test`, with an edit before each round. CI calls the tasks one after another, so it does not show there.

`test` cannot need `check`, because `release.yml` calls named tests where Blood is not installed.

- [ ] In `dev checks`, no two steps that call Blood overlap
- [ ] `check --variant assumptions` still runs beside the others
- [ ] `dev checks` passes repeatedly with a `dev` built from `main`

Ruled out: `blood --slot check`. Blood does not document what a slot separates, and the loop is too rarely wrong to prove it.
