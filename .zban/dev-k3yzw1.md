---
title: Read npm packages from the projects of a monorepo
status: in-progress
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-a5z5we
created_at: 2026-12-27T19:08:39Z
---

Goal: in a monorepo, `dev npm` never leaves out a package without a word, and a project declares its own packages.

Items: REQ-NPM-PROJECTS, REQ-PROJECT-NEEDS. The operator decided on 2026-12-27 that 0.5 is not ready without this.

`dev-npm` takes the nearest `dev.toml` now and merges nothing. With projects, `dev npm pack` at the root would leave out what a project declares, and in the folder of a project it would miss `client` and `workflow` of the root.

```toml
# dev.toml at the root: how the repository publishes
[extension.npm]
client = "pnpm"
workflow = "release.yml"
environment = "release"
```

```toml
# packages/mara-npm/dev.toml: what this project publishes
[task.programs]
needs = [{ root = true, task = "build" }]
run = "scripts/copy-programs.sh"

[[extension.npm.package]]
name = "@convesoft/mara"
from = "."
program = "dist/{platform}/mara"
platforms = ["linux-x64-gnu", "linux-arm64-gnu"]
```

The paths of a package stay inside the folder of its `dev.toml`. If a program is built elsewhere, as in mara, a task of the project copies it in first. This was the idea of the operator.

- [x] The settings `client`, `workflow`, `environment` and `license` belong to the root. In a project they are an error that says so
- [x] At the root, `init`, `pack` and `verify` cover the packages of the root and of all projects, and in the folder of a project only those of that project
- [x] The same package name in two files is an error that names both
- [x] A project without a `LICENSE` file of its own gets those of the root, and says so if there is none at all
- [x] `publish` does not change, because it uploads the tarballs in a folder
- [x] `dev-npm` finds projects with the code of `dev`, so `exclude` counts here too
- [x] Moved to `dev-z44d4r`: `root = true` in place of `project` in `needs`, and `--root` beside `--project`, so that a task of a project can need one of the root. The operator chose this on 2026-12-27. Rejected: `"."` reads as the current folder and means that in `from`, and `"/"` and `"//"` read much the same. `"root"` or the name of the repository as a project can be the name of a folder. `workspace` means all packages in Cargo and npm
- [x] Other extensions: say in the documentation that `dev` hands them no settings of the projects, and that each reads what it needs

`dev npm pack` runs no tasks. A repository that copies programs declares a task which needs the copying and then calls `dev npm pack`.

This touches what a release publishes, so it gets `thermo-nuclear-review`.
