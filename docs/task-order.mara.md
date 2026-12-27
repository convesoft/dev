# Task order

`needs` names the tasks that must succeed first. A task with `needs` and no command is a group. By convention, `checks` is everything that must pass before hand-in.

```toml
[task.check.variant.assumptions]
run = ["zban check", "mara --no-daemon project validate"]

[task.checks]
needs = ["check", { task = "check", variant = "assumptions" }, "test"]
```

## Requirements

---

<a id="01MAT5N01PTPYPRSV11MS31GF5"></a>

### Run needed tasks first

| Type | Requirement |
| --- | --- |
| ID | REQ-NEEDS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A task starts only after every task in its `needs` has succeeded. An entry names a task, or a task with a variant. Only `needs` orders steps.

---

<a id="01MAT5N01PC9DTZP7AD2HJNEVX"></a>

### Run a shared dependency once

| Type | Requirement |
| --- | --- |
| ID | REQ-NEEDS-ONCE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A step that several tasks need runs once in each call of `dev`.

---

<a id="01MAT5N01PZ3CAMDKNEW0DGYZM"></a>

### Finish the other group members after a failure

| Type | Requirement |
| --- | --- |
| ID | REQ-GROUP-FAILURE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

A failed member does not stop the other members of a group. `dev` skips what depends on the failed step, lists every result as passed, failed or skipped, and exits with an error.

---

<a id="01MAT5N01PB7RGZJK639DAMS69"></a>

### Refuse arguments to a group

| Type | Requirement |
| --- | --- |
| ID | REQ-GROUP-ARGUMENTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

A group does not accept task arguments. With arguments, `dev` starts nothing and reports an error.

---

<a id="01MAT5N01PZQ1D5SDEXRZ1QV15"></a>

### Run independent steps in parallel

| Type | Requirement |
| --- | --- |
| ID | REQ-PARALLEL-STEPS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

Steps that do not need each other run at the same time. The [weight](queue.mara.md) of each step sets the limit:

| Weight | Limit |
| --- | --- |
| `light` | The step takes no slot. One call runs at most as many `light` steps at once as the machine has CPU threads |
| `shared` | The step takes one slot. On a machine with one slot, these steps run one after another |
| `exclusive` | The step runs alone |

If a call has several steps, `dev` prints a line when a step starts. It prints the whole output of the step as one block when the step ends. If a call has one step, the step writes directly to the terminal.

A signal reaches every running step.

## Decisions

---

<a id="01MAT5N01P4J53QSQ94D3HN4R8"></a>

### Let only needs order steps

| Type | Decision |
| --- | --- |
| ID | ADR-NEEDS-ORDERS |
| Status | Accepted |
| Justifies | [REQ-NEEDS](#01MAT5N01PTPYPRSV11MS31GF5) |

`needs` orders steps. `affected_by` selects projects and never orders steps. Rejected: deriving the order of steps from project dependencies.

---

<a id="01MAWFRJ4AY3WDC2H0SNKY54P3"></a>

### Let the slots limit parallel steps

| Type | Decision |
| --- | --- |
| ID | ADR-PARALLEL-SLOTS |
| Status | Draft |
| Justifies | [REQ-PARALLEL-STEPS](#01MAT5N01PZQ1D5SDEXRZ1QV15) |

Other calls of `dev` share the machine with this one, and only the slots count the work of all of them. So `dev` has no option for the number of parallel steps. Rejected: one slot for a whole group, as when one task calls Nx. Then the machine runs more heavy work than it has slots for.
