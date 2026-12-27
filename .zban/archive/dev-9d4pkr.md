---
title: Suggest and check the limits of a machine in dev doctor
status: done
type: feature
discovered_from: dev-b6g0a9
created_at: 2026-12-27T15:46:40Z
closed_at: 2026-12-27T16:46:56Z
---

Goal: the operator sets up a new machine without working out its limits, and learns when a limit is too high for it.

Berth had both, and the operator asked for them on 2026-12-27. They gave the word to start with the proposal below on the same day.

## Proposal

- [x] Without a settings file, `dev doctor` prints a complete one that fits the machine. It does not write it, because the file turns the queue on (ADR-QUEUE-SWITCH). A missing file is no error, so a CI runner still passes
- [x] `dev doctor` warns if `memory_high` or `memory_max` is above what the machine or an enclosing control group allows, or if there are more slots than CPU threads. It names the key and a better value, and still succeeds
- [x] `docs/queue.mara.md` has a requirement for both, before the code

Formulas of Berth, which gave sensible values on three machines:

- `memory_max`: 75% of the memory, or less if an enclosing group has a lower `memory.max`.
- `memory_high`: the lowest of 60% of the memory, 80% of `memory_max` and the `memory.high` of an enclosing group.
- Slots: one for every 4 CPU threads and 2 GiB of `memory_high`, from 1 to 4.
- `memory_high` of `[project.default]`: 80% of the one above, or all of it with one slot.

Berth also suggested `CARGO_BUILD_JOBS`. `dev` knows no build tool, so it does not.

## Not in this change

The introduction of `docs/queue.mara.md` keeps its `[guard]` example. The work on the hook (dev-rpw628) owns the example and makes it true.

## Seen

`dev doctor` 0.4.0 accepts `memory_high = "900G"` without a word.

## Summary of Changes

- Without a settings file, `dev doctor` prints a complete one with limits that fit the machine, and never writes it (REQ-LIMITS-SUGGESTED).
- With one, it warns about ceilings above what the machine or a control group around `dev` allows, also those of a project, and about more slots than CPU threads (REQ-LIMITS-CHECKED).
- `dev/limits.blood` holds the formulas of Berth as pure functions (ADR-LIMIT-FORMULAS) and reads the facts of the machine (REQ-LIMITS-MEASURED). The slices of `dev` do not count, because their limits come from the settings file.

Proof: `dev checks` passes on the final commit. The program ran with a private home directory and no settings file, good settings, limits that are too high, and broken settings.

Not tried: ARM64 outside CI, and a real container. If the settings file is gone and `nest_under` was not the default, `dev doctor` counts the old limits of the nested slice of `dev`.
