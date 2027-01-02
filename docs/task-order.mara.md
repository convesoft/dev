# Task order

`needs` names the tasks that must succeed first. A task with `needs` and no command is a group. By convention, `checks` is everything that must pass before hand-in.

```toml
[task.check.variant.assumptions]
run = ["zban check", "mara --no-daemon project validate"]

[task.checks]
needs = ["check", { task = "check", variant = "assumptions" }, "test"]
```

Steps that do not need each other run side by side, so a group takes about as long as its slowest member. The output of each step appears as one block when the step ends:

```text
dev: check: started
dev: test: started
dev: check: output:
0 findings
dev: test: output:
12 passed
dev: check: passed
dev: test: passed
```

The [weight](queue.mara.md) of a task says how many run at once. Give quick checks the weight `light`, so that they take no slot. Two steps that write the same files, such as a build directory, must not run at once: let one need the other. The input of the steps is empty, so call a task that asks for input alone.

A machine without a settings file, such as a CI runner, runs `shared` steps one after another. To run more of them at once, a workflow can write the file:

```yaml
- run: mkdir -p ~/.config/dev && echo 'slots = 2' > ~/.config/dev/config.toml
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
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

Steps that do not need each other run at the same time. The [weight](queue.mara.md) of each step sets the limit:

| Weight | Limit |
| --- | --- |
| `light` | The step takes no slot. One call runs at most as many `light` steps at once as `dev` may use CPU threads |
| `shared` | The step takes one slot. One call runs at most as many `shared` steps at once as the machine has slots, so with one slot they run one after another. They also do so without a valid [settings file](queue.mara.md#01MAVSCXQ8695D2ZRTWWJJBPD7), and in a call that uses the [slot of its parent](queue.mara.md#01MAT5N01PR6W5C20YGHKWJ0XQ) |
| `exclusive` | No other step of the call runs beside it. It starts when no `light` or `shared` step can |
| `long_running` | The same, after the `exclusive` steps |

A step does not use up its [wait limit](queue.mara.md#01MAT5N01P5QZPE8S6NS1HDHTV) while another step of the same call runs in the queue.

If a call has one step, the step writes directly to the terminal. If it has several, `dev` prints a line when a step starts, and one while it waits for a slot. When the step ends, `dev` prints its whole output as one block, also after a failure or a signal. The bytes go to the standard output or error of `dev`, as the step wrote them. If both lead to the same place, they keep their order. `dev` keeps the output in a file without a name until then, in `TMPDIR`, or else in `/var/tmp` or `/tmp`. If it cannot keep or print all of it, it says so, and the step counts as failed. A line of `dev` that cannot be printed fails no step.

`dev` prints one thing at a time, in the order in which it happened. A step starts when the output of those that it needs is printed, because lost output fails them. So a slow reader delays such a step, and a `long_running` one, but no step that needs nothing. After SIGTERM ended every step, or any signal a `long_running` one, the reader has 10 more seconds. The list of results gets at least one second, because it can lead somewhere else than the output.

The standard input of these steps is empty, because they cannot share a terminal. A `long_running` step is the exception: it reads the input of `dev` and writes directly to its output, because nobody could see the messages of a server otherwise.

A signal reaches every running step, and no other step starts after it. `dev` lists the results when all of them have ended. If a step that ran at that time failed, `dev` exits with its status. Otherwise the signal [cancels the call](processes.mara.md#01MAT5N01P33MPA9ZKNKH2B76N), also if every command handled it and succeeded, or if `dev` only printed the last output. So a script never goes on as if all steps had passed. A `long_running` step is the exception, because a signal is the usual way to end a server: if it handles the signal and succeeds, so does the call. A signal that the caller of `dev` blocks reaches the running commands, but does not cancel the call.

---

<a id="01MB9GMX88VBEPB8BVHFK8WAX7"></a>

### Reuse a successful task only when its inputs and outputs are known

| Type | Requirement |
| --- | --- |
| ID | REQ-CACHE-ELIGIBILITY |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

A deterministic task may opt into reuse through an extension that identifies all inputs and promised outputs. Match the project, task, variant, resolved command, arguments, working directory relative to the checkout, relevant files, consumed outputs, toolchain, target and environment. A focused test pass covers only the same invocation.

| Task or condition | Action |
| --- | --- |
| Check with matching inputs and no promised files | Report the earlier pass. |
| Build or test with matching inputs and promised files | Restore every promised file and its permissions before dependents start. Preserve unrelated files. |
| Missing inputs, unsupported command, changed inputs or incomplete restoration | Run the task. |
| Previous failure, cancellation or untrusted result | Run the task. |
| Setup, cleanup, long-running process, publication or other external side effect | Always run the command. |

---

<a id="01MBB049QA5ZDEF2E6R6KX882Y"></a>

### Match the invocation and its effective inputs

| Type | Requirement |
| --- | --- |
| ID | REQ-CACHE-KEY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-EXTENSION-INPUTS](adapters.mara.md#01MB9JHZTAZFHTCDWMVP6HBS46) |

For a described task, match the project, task, variant, arguments, names of promised files, working directory relative to the repository, platform, extension and helper programs, tool identities, and the effective values of named environment variables. An unset variable differs from an empty one. Keep argument boundaries and test filters intact.

Match the contents and modes of declared files and consumed prerequisite outputs. Include names, additions, removals and ignored files in directory trees. Include the checked-out revision and working files of submodules. Skip Git's administrative files. A missing input, symbolic link in the inputs, unsupported file type or read error prevents reuse. The paths and top-level directory modes of two linked checkouts can differ. A working directory outside the checkout, or whose path leaves the checkout or crosses a symlink on the way, prevents reuse. Match both the invoked program location, with the links in its directory resolved, and the resolved program. The order imposed by `needs` alone adds no inputs.

---

<a id="01MBB049QA45S6C25MDQJQH84E"></a>

### Share successful checks across trusted worktrees

| Type | Requirement |
| --- | --- |
| ID | REQ-CACHE-PASS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-EXTENSION-INPUTS](adapters.mara.md#01MB9JHZTAZFHTCDWMVP6HBS46) |

Local calls reuse passes by default. Set `DEV_CACHE=0` in the calling environment to run every task and store nothing. Only an unset variable or `1` allows reuse. Task settings cannot change this. CI and GitHub pull request runs neither read nor write these passes. Run untrusted code in a separate clone with no access to the trusted user's files. This local cache assumes that worktrees sharing a Git directory trust one another.

After prerequisites succeed, a task with a complete description can reuse a matching pass. Report `running`, with the reason, or `reused pass` on standard error for eligible checks. A signal that arrives by the end of this report cancels the call, also if nobody reads standard error. A hit satisfies dependents without rerunning the command. `setup`, `clean`, `cleanup`, `publish`, long-running tasks and release operations always run. Extensions must decline other commands with side effects.

Store only successful, uninterrupted checks whose inputs still match after execution. Each record in the shared Git directory carries a fingerprint, the originating commit, the duration, and the path, permissions and digest of each promised file. Never store raw environment values or task output. Readers must see only complete records, even with concurrent writers. If the record is missing, corrupt or inaccessible, run the task. Cache failures never change its exit status.

---

<a id="01MBB5D6DF7EY6H0KMDSMV5ASR"></a>

### Keep the promised files of a successful run

| Type | Requirement |
| --- | --- |
| ID | REQ-CACHE-OUTPUTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-EXTENSION-INPUTS](adapters.mara.md#01MB9JHZTAZFHTCDWMVP6HBS46) |

When a described task succeeds, copy each file that it promised into the shared Git directory before storing the pass. Copy nothing else, such as scratch files or the caches of a compiler. Only the user can read the copies. Each one is independent of the checkout that it came from.

If a promised file is missing, is no regular file, changes during the copy or has a set-user-ID, set-group-ID or sticky bit, store no pass. The same holds if another described call in this checkout promised the same file and ran at the same time, because the copy could be from either one. The task still succeeds.

---

<a id="01MBB5D6DFDE6FP1B9QC0XYA1G"></a>

### Restore every promised file before reporting a pass

| Type | Requirement |
| --- | --- |
| ID | REQ-CACHE-RESTORE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-EXTENSION-INPUTS](adapters.mara.md#01MB9JHZTAZFHTCDWMVP6HBS46) |

Before a task with promised files reuses a pass, put every one of them into the checkout with its contents and permissions. Leave a file that is already correct untouched, which needs no copy. Check all copies for the others first, and then replace each file in one step. A signal before the first replacement ends the call and changes no promised file. Keep all other files. Steps that need the task start afterwards.

If a copy is missing or damaged, or a file cannot be replaced, run the task. A restoration that stops halfway never counts as a pass. Only the description decides where files go. The message names the commit of the original run and the number of files, as in `reused pass from COMMIT, with 2 files`.

---

<a id="01MBB6VGEVNW89EPTBC12G9PZK"></a>

### Keep the local cache within a limit

| Type | Requirement |
| --- | --- |
| ID | REQ-CACHE-RETENTION |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-CACHE-OUTPUTS](#01MBB5D6DF7EY6H0KMDSMV5ASR) |

The records and copies of a clone take at most 2 GiB. When a call stores or reuses a pass and the cache is above that, remove the results that were unused for the longest time first. A copy stays while another result needs it. At least once a day of use, also remove results that nobody used for 30 days, damaged records, and copies that have belonged to no record for a day, such as those of an interrupted call. A group stores its records only at its end, so its copies can wait that long. A time far in the future counts as old, because a wrong clock set it.

Never remove a file that was written, or a record that was used, in the last ten minutes, because a call can still need it. So many large results in a short time can exceed the limit for that long. A call that is reading a copy finishes with it. A removed result is an ordinary miss. If a record cannot be removed, its copies stay.

Remove nothing outside this cache. Each clone has its own, and the caches of compilers stay as they are.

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
| Status | Accepted |
| Justifies | [REQ-PARALLEL-STEPS](#01MAT5N01PZQ1D5SDEXRZ1QV15) |

Other calls of `dev` share the machine with this one, and only the slots count the work of all of them. So `dev` has no option for the number of parallel steps. Rejected: one slot for a whole group, as when one task calls Nx. Then the machine runs more heavy work than it has slots for. A machine without a settings file has nobody who set a limit, so `shared` steps run one after another there. Rejected: a setting only for CI, because a workflow can write the same file.

---

<a id="01MAWJ0VNBV20AJE550FWRRWNN"></a>

### Give each parallel step a process of its own

| Type | Decision |
| --- | --- |
| ID | ADR-STEP-PROCESS |
| Status | Accepted |
| Justifies | [REQ-PARALLEL-STEPS](#01MAT5N01PZQ1D5SDEXRZ1QV15) |

If a call has several steps, `dev` runs each one in a copy of itself. The copy waits for the slot, starts the commands, passes signals on and stops what they left running, as `dev` does for a single step. It ends with `dev`. So the system knows which process belongs to which step, also after its parent has ended. Rejected: one process for all steps. It cannot tell a background process that a finished step may keep from one that a signal must stop.

---

<a id="01MAWSRQKQGFNXYD9ANA511EXR"></a>

### Let dev print the output of all steps

| Type | Decision |
| --- | --- |
| ID | ADR-ONE-PRINTER |
| Status | Accepted |
| Justifies | [REQ-PARALLEL-STEPS](#01MAT5N01PZQ1D5SDEXRZ1QV15) |

`dev` itself reads what all steps write and decides in which order it is printed. A step writes nothing for the user, so one that holds a slot never waits for a reader, which can itself wait for that slot. For each block, `dev` starts one short process that writes it, and the next one only after that. `dev` would stand still if it had to wait for the reader itself.

If a step leaves a process behind that still holds its output, another process reads on in a session of its own when `dev` ends. Without it, what was left behind would fail at its next message.

After SIGKILL to `dev`, the output that is not printed yet is lost, and what the steps left running can fail at its next write. This is accepted, because the caller loses the result of the call anyway.

Rejected: a printing process for each step, which prints the block also after SIGKILL to `dev`. Several processes then had to agree on the order, on who holds the output and on who gets a signal, and each review found a case where they did not. Rejected: a file as the output of a step. A script that writes to `/dev/stderr` would then delete what the step wrote before.

---

<a id="01MB9GMX88RDVA62EJX1YDQA8C"></a>

### Share completed task results within one clone

| Type | Decision |
| --- | --- |
| ID | ADR-TASK-CACHE |
| Status | Accepted |
| Justifies | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

Trusted worktrees of one clone can share successful checks and build outputs. An external pull request cannot supply results to this cache. Extensions identify inputs and outputs. The runner matches inputs, stores results and restores files. Each native tool manages its own intermediate files.

`needs` orders steps. If a test reads a binary, its identity depends on that binary. If a test waits for a lint command only because the two cannot run together, changing a lint rule alone leaves the test inputs unchanged.

A pass alone cannot supply an executable in a fresh checkout. A Git tree alone misses inputs such as ignored files and inherited variables.
