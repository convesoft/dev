# Projects

A monorepo declares its projects. A repository without them is one project.

```toml
[project.engine]
path = "crates/engine"

[project.engine.task.test]
run = "cargo nextest run -p engine"

[project.npm]
path = "packages/npm"
depends_on = ["engine"]

[project.npm.task.pack]
run = "node scripts/pack.mjs"
needs = [{ project = "engine", task = "build", variant = "release" }]
```

`depends_on` says whose changes affect a project. [Task order](task-order.mara.md) comes from `needs`.

Run everything in CI on the main branch. It finds what an affected run skipped because of a missing `depends_on`. Each repository sets this up in its own CI workflow. `dev` does not enforce it.

## Requirements

---

<a id="01MAT5N01PH4TFEP9HSDJ5RS7Q"></a>

### Run a task in every project that has it

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-RUN |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev <task>` runs the task in every project that declares it, and the repository's own task if there is one. `--project <name>` selects one project. `dev list` includes the projects and their tasks.

---

<a id="01MAT5N01P07TPMA5ZXPZ9REQT"></a>

### List the projects when arguments are ambiguous

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-ARGUMENTS |
| Status | Draft |
| Enforcement | Behavioral |
| Derives from | [REQ-ARGUMENTS-ONE-STEP](command-line.mara.md#01MAT5N01PWABWT7A80KW80BB4) |

If a call with task arguments selects steps in several projects, `dev` starts nothing and lists the projects to choose from.

---

<a id="01MAT5N01P8WVPSPMT9T1P6EXB"></a>

### Run project commands in the project directory

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-CWD |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A project task without `cwd` runs in the project's `path`.

---

<a id="01MAT5N01P327SGZWREQNBWFMH"></a>

### Need a task of another project

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-NEEDS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A `needs` entry can name a task of another project. Such an entry implies `depends_on` for that project.

---

<a id="01MAT5N01PCEWE6KA4EYADDNTY"></a>

### Compare the working tree with the base commit

| Type | Requirement |
| --- | --- |
| ID | REQ-AFFECTED-CHANGES |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`--affected` compares the working tree with the base commit. Uncommitted and untracked files count, ignored files do not. A change anywhere in the Git repository counts, also outside the directory of `dev.toml` and in submodules at any depth. An untracked directory that Git cannot read counts as a change.

The base commit is the merge base of `HEAD` and the default branch of the remote. `--base <revision>` uses that revision instead of the default branch. If branches were merged into each other, there can be several merge bases, and the one that `git merge-base` prints counts. `--base` without `--affected` is an error.

---

<a id="01MAV7N4AP01SBE6V8H6WSJPX5"></a>

### Refuse to guess the base commit

| Type | Requirement |
| --- | --- |
| ID | REQ-AFFECTED-BASE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

The default branch is the one that `refs/remotes/<remote>/HEAD` names. The remote is `origin`, or the only one.

If there is no such branch, no such revision or no merge base, `dev` starts nothing, exits with 2 and says how to name a base. It does the same in a shallow clone, whose cut history can lead to a wrong base. It never runs everything or nothing instead.

---

<a id="01MAT5N01P225J3SDB06K1RGJ3"></a>

### Use the task's affected command

| Type | Requirement |
| --- | --- |
| ID | REQ-AFFECTED-COMMAND |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

With `--affected`, each kept step runs `affected` if its task declares it, and `run` otherwise. `{base}` in `affected` becomes the full ID of the base commit, also inside a word. `affected` gets the same `args`, arguments of the caller and `{args}` as `run`.

A variant that replaces `run` does not inherit `affected`, because it belongs to the command that is replaced. `affected` without `run` is an error in `dev.toml`.

---

<a id="01MAT5N01PJ8484PB086DDAGXM"></a>

### Treat a repository without projects as one

| Type | Requirement |
| --- | --- |
| ID | REQ-AFFECTED-REPOSITORY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

In a repository without projects, any change affects every task. Without a change, `--affected` runs nothing, says so and succeeds.

---

<a id="01MAT5N01PE1QVEHHNA8VMPJZ5"></a>

### Keep changed projects and their dependents

| Type | Requirement |
| --- | --- |
| ID | REQ-AFFECTED-PROJECTS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`--affected` keeps the projects whose files changed and the projects that depend on them. A changed file outside every project affects all projects.

## Risks

---

<a id="01MAT5N01PARH97VXYYVMDZA03"></a>

### A missing depends_on makes affected runs skip work

| Type | Risk |
| --- | --- |
| ID | RISK-MISSING-DEPENDENCY |
| Status | Accepted |
| Kind | Operational |
| Threatens | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev` cannot detect a project dependency that nobody declared. `--affected` then skips the dependent project.
