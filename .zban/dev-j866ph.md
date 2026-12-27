---
title: Publish with tasks and extensions
status: draft
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-k3yzw1
created_at: 2026-12-27T19:53:29Z
---

Goal: each project declares what it publishes, and one `dev release publish` publishes all of it.

Items: REQ-NPM-VERSION, REQ-EXTENSION-TASK, ADR-EXTENSION-TASK, REQ-RELEASE-VERSION, REQ-RELEASE-PUBLISH-TASKS, ADR-RELEASE-TASKS. The operator agreed to this form on 2026-12-27.

```toml
# dev.toml at the root
[release]
tag = "v{version}"
version = { extension = "cargo" }
publish = { task = "publish" }
```

```toml
# packages/mara-npm/dev.toml
[task.pack]
extension = "npm"

[task.publish]
extension = "npm"
needs = ["pack"]
```

```toml
# crates/dev.toml
[task.publish]
extension = "cargo"
```

- [ ] `extension = "npm"` in a task, in place of `run`
- [ ] `version` in `[release]`, from an extension or from one line of a file. `read_version` and `set_version` stay for special cases
- [ ] `publish = { task = "publish" }` in `[release]` names the task. `dev release publish` runs it in the root and in every project that has it, and what it needs before the tag
- [ ] A project takes `publish` from the root, or names another task in its own `[release]`, as REQ-RELEASE-DEFAULTS says. A `tag` in a project stays an error until dev-ttdw0d
- [ ] `dev release plan` and `--dry-run` show these tasks in their order, and which of them run before the tag
- [ ] `version` accepts a list of files
- [ ] `dev npm version` reads and writes `package.json`, for `version = { extension = "npm" }`. No repository of the operator has its version there yet, so a test repository is enough
- [ ] `dev release publish --dry-run` calls each `publish` task of an extension with `--dry-run`, so that a missing package, a wrong file or a client that is too old shows before the tag. The operator suggested this on 2026-12-27. Decide what it does if the packed files are not there yet: say that they were not checked, and never count that as a pass
- [ ] Each extension with `publish` accepts `--dry-run` and changes nothing with it
- [ ] `dev npm publish` takes the version from `DEV_VERSION`, and finds the packed files without a folder in the call
- [ ] A command in `publish` of `[release]` works as before, so `dev` and zban change nothing
- [ ] ADR-EXTENSION, REQ-EXTENSION-SETTINGS, REQ-RELEASE-SECTION, REQ-RELEASE-PUBLISH and REQ-RELEASE-ARGUMENTS change with the code

To settle when it is built:

- [ ] Files in `assets` can come from a task that runs before the tag. So their check moves after these tasks, and a dry run can only name the missing ones
- [ ] Arguments after `--` when several projects have the named task: refuse them, as REQ-PROJECT-ARGUMENTS does
- [ ] Try the list of files with zban, which has its version in `src/package.blood` and `src/command.blood`. Then its script `scripts/version.mjs` can go. A change there needs a plan and a thread of its own

A folder that publishes to two registries lists two commands in `run`, or becomes two projects.

This publishes releases, so it gets `thermo-nuclear-review`.
