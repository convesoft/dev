# Decisions

These decisions and risks span several topics.

One planner serves every command. It turns the configuration and the selection into a list of steps.

```text
load(root)                         -> Config     parse and validate dev.toml once
select(Config, Request, Changes)   -> Selection  projects, variants, changed
plan(Config, Selection)            -> [Step]     pure, no side effects
run([Step], Queue)                 -> [Result]   the only code that starts processes

StepId = { project?, task, variant? }
Step   = { id, commands: [argv], cwd, env, needs: [StepId], weight }
Weight = light | shared | exclusive | long_running
Result = { id, outcome: passed | failed(status) | skipped(because), duration }

facts(Config, git, forge)          -> [Package]    versions, tags, finished releases
next([Package], Override)          -> ReleasePlan  pure
```

## Architecture

---

<a id="01MAT5N01PA3J38RB7N1MX5ACA"></a>

### Plan first and run the same list

| Type | Decision |
| --- | --- |
| ID | ADR-ONE-PLANNER |
| Status | Accepted |
| Justifies | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

Planning has no side effects. Only `dev merge --plan` builds a [merge candidate](setup.mara.md) and removes it again, because nothing else shows a conflict and the combined `dev.toml`. `--plan` prints the list of steps, and running executes the same list. One module starts processes. A CI job matrix is that list as JSON. The agent hook, `t3.json` and CI call the command line and contain no rules of their own. Rejected: separate logic for preview and execution.

---

<a id="01MAT5N01P50WRY7Z6RS67ECQZ"></a>

### Run without a background daemon

| Type | Decision |
| --- | --- |
| ID | ADR-NO-DAEMON |
| Status | Accepted |
| Justifies | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev` leaves no process of its own running after a call. The queue needs none either. A slot is a file lock, which the kernel releases when its `dev` process ends. Rejected: a background service that grants slots.

---

<a id="01MAT5N01PVWCYNKGVR0R0PQ1B"></a>

### Write a small native binary in Blood

| Type | Decision |
| --- | --- |
| ID | ADR-BLOOD-BINARY |
| Status | Accepted |
| Accepts | [RISK-BLOOD-CHANGES](#01MAT5N01PQSA0DRH74PCDC4RJ) |
| Justifies | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev` is one native binary written in Blood. The repository pins the compiler version, and each upgrade is a change of its own.

---

<a id="01MAT5N01PTBHB25A8VT1QTJ84"></a>

### Install one version on each machine

| Type | Decision |
| --- | --- |
| ID | ADR-ONE-INSTALLED-VERSION |
| Status | Accepted |
| Accepts | [RISK-SINGLE-POINT](#01MAT5N01PP9VGMQMDF6ZF5M19) |
| Justifies | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

Each machine has one installed `dev`, and CI installs a fixed version. Repositories do not pin a version, because two versions on one machine could disagree about the queue. The declared commands still work without `dev`. Rejected: pinning or downloading a version for each repository.

## Risks

---

<a id="01MAT5N01PQSA0DRH74PCDC4RJ"></a>

### Blood changes often

| Type | Risk |
| --- | --- |
| ID | RISK-BLOOD-CHANGES |
| Status | Accepted |
| Kind | Operational |
| Threatens | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Blood is pre-alpha and breaks compatibility between releases. An upgrade can break the build or the behavior of `dev`.

---

<a id="01MAT5N01PP9VGMQMDF6ZF5M19"></a>

### A broken dev stops every repository

| Type | Risk |
| --- | --- |
| ID | RISK-SINGLE-POINT |
| Status | Accepted |
| Kind | Operational |
| Threatens | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Every repository on a machine depends on the same `dev`, so one faulty version affects all of them.
