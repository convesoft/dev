---
title: Suggest and check the limits of a machine in dev doctor
status: draft
type: feature
discovered_from: dev-b6g0a9
created_at: 2026-12-27T15:46:40Z
---

Goal: the operator sets up a new machine without working out its limits, and learns when a limit is too high for it.

Berth had both, and the operator asked for them on 2026-12-27. The design below is a proposal. The operator wants to discuss other things first, so do not start before they say so.

## Proposal

- [ ] Without a settings file, `dev doctor` prints a complete one that fits the machine. It does not write it, because the file turns the queue on (ADR-QUEUE-SWITCH). A missing file is no error, so a CI runner still passes
- [ ] `dev doctor` warns if `memory_high` or `memory_max` is above what the machine or an enclosing control group allows, or if there are more slots than CPU threads. It names the key and a better value, and still succeeds
- [ ] `docs/queue.mara.md` has a requirement for both, before the code

Formulas of Berth, which gave sensible values on three machines:

- `memory_max`: 75% of the memory, or less if an enclosing group has a lower `memory.max`.
- `memory_high`: the lowest of 60% of the memory, 80% of `memory_max` and the `memory.high` of an enclosing group.
- Slots: one for every 4 CPU threads and 2 GiB of `memory_high`, from 1 to 4.
- `memory_high` of `[project.default]`: 80% of the one above, or all of it with one slot.

Berth also suggested `CARGO_BUILD_JOBS`. `dev` knows no build tool, so it does not.

## In the same change

- [ ] The introduction of `docs/queue.mara.md` no longer shows `[guard]`. It belongs to the deferred hook (dev-rpw628), and `dev` 0.4.0 refuses a `dev.toml` that has it

## Seen

`dev doctor` 0.4.0 accepts `memory_high = "900G"` without a word.
