# Projects

In a monorepo, each folder with a `dev.toml` of its own is a project. A repository without such folders is one project.

```text
dev.toml                 the tasks of the whole repository, if there are any
server/dev.toml          the project "server"
web/dev.toml             the project "web"
services/mail/dev.toml   the project "services/mail"
```

A project is a folder with tools of its own, such as a server in Go or a web app. The packages inside it stay with the package manager. Its `dev.toml` declares tasks as in any other repository:

```toml
# web/dev.toml
format = 1
affected_by = ["server/helmet.json", "i18n/**"]

[task.test]
run = "pnpm test"
needs = [{ project = "server", task = "build" }]
```

`affected_by` lists the files outside the folder that the project uses. [Task order](task-order.mara.md) comes from `needs`.

A `dev.toml` can be there for another reason, such as an example or the input of a test. The one at the root names such folders:

```toml
exclude = ["tests/fixtures/**"]
```

Two choices work together, and each also works alone:

```sh
dev test --changed --variant affected
```

- `--changed` lets `dev` choose the projects.
- `--variant affected` lets the tool of each project choose inside it, such as the packages or the tests. `dev` gives the name of the variant no meaning.

A tool can miss a change outside the folder of its project. So the settings of that tool must name such files too, for example `forceRerunTriggers` of Vitest. If it has no such setting, leave out the variant.

Keep only quick checks of the whole repository at the root, such as the format, because every change runs them. Give each language a folder of its own.

Run everything in CI on the main branch. It finds what an affected run skipped because of a file that `affected_by` lacks. Each repository sets this up in its own CI workflow. `dev` does not enforce it.

## Requirements

---

<a id="01MAWCVE9ED6SDB35P2GNXK9MQ"></a>

### Find the projects by their dev.toml

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-FOUND |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Every folder below the root with a `dev.toml` is a project, and its path from the root is its name. Files that Git ignores and submodules do not count, nor do folders that fit a pattern in `exclude` of the root.

---

<a id="01MAT5N01PH4TFEP9HSDJ5RS7Q"></a>

### Run a task in every project that has it

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-RUN |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

At the root, `dev <task>` runs the task in every project that declares it, and the repository's own task if there is one. In the folder of a project, it runs only the task of that project. `--project <name>` selects one project, and can be given several times. `--root` selects the repository's own task, also together with `--project`. Projects run side by side by the rules for the [members of a group](task-order.mara.md). `dev list` includes the projects and their tasks.

---

<a id="01MAWDAAGNSG73Z5PZT8Y0XZBC"></a>

### Run the task where a project lacks the variant

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-VARIANT |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

If a call names a variant and selects several projects, a project whose task lacks that variant runs the task without it. If the task has it in no project of the repository, `dev` starts nothing and says so.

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

A project declares its tasks in the `dev.toml` in its `path`. A task without `cwd` runs there, and `cwd` starts there.

---

<a id="01MAWF7WEY46S2VKG3NEWYJDBN"></a>

### Add the settings of a project to those of the root

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-SETTINGS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

A project adds to the settings of the root and never has to repeat them:

- The variables in `[env]` of the root reach the commands of every project. If a project sets the same variable, its own value counts there.
- `dev setup` runs the commands of the root first and then those of each project. In the folder of a project, it runs those of the root and of that project. `dev cleanup` goes the other way: the projects first, the root last.
- `dev doctor` checks the programs of the root and of all projects, and names the project that needs a missing one.

---

<a id="01MAT5N01P327SGZWREQNBWFMH"></a>

### Need a task of another project

| Type | Requirement |
| --- | --- |
| ID | REQ-PROJECT-NEEDS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A `needs` entry can name a task of another project. With `root = true` in place of `project`, it names a task of the root. If that other project is affected, so is this one.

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

### Keep the projects that a change affects

| Type | Requirement |
| --- | --- |
| ID | REQ-AFFECTED-PROJECTS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`--changed` keeps a project if one of these is true, and says for each project which one:

- A file anywhere in its folder changed, also in a project inside it.
- A changed file fits one of its patterns in `affected_by`, which start at the root of the repository.
- One of its tasks needs a task of an affected project. The root does not count here, because every change affects it.
- A file changed that is in no project and fits no `affected_by`. It affects all projects.

The folder of the root is the whole repository, so any change keeps the tasks of the root. Without a change, `dev` runs nothing, says so and succeeds.

## Risks

---

<a id="01MAT5N01PARH97VXYYVMDZA03"></a>

### A file that affected_by lacks makes affected runs skip work

| Type | Risk |
| --- | --- |
| ID | RISK-MISSING-DEPENDENCY |
| Status | Accepted |
| Kind | Operational |
| Threatens | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

A project can use a file of another project that nobody listed in `affected_by`. `dev` cannot detect that, and an affected run then skips the project.
