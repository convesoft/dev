# dev documentation

`dev` is one command to set up, build, test, check and release any repository. It runs the commands that a repository declares in `dev.toml`.

- [Product](product.mara.md) covers the goals and the scope.
- [Command line](command-line.mara.md) covers commands, arguments, output and help.
- [Configuration](configuration.mara.md) covers the `dev.toml` format and task keys.
- [Variants](variants.mara.md) covers named versions of a task.
- [Task order](task-order.mara.md) covers `needs` and groups.
- [Processes](processes.mara.md) covers streams, exit status, signals and long-running tasks.
- [Projects](projects.mara.md) covers monorepos and affected selection.
- [Setup](setup.mara.md) covers checkouts, worktrees and T3 Code.
- [Merging](merge.mara.md) covers checking a reviewed commit and publishing it to a shared branch.
- [Machine queue](queue.mara.md) covers weights, slots, limits and the guard.
- [Releases](releases.mara.md) covers versions, tags, notes and publishing.
- [npm](npm.mara.md) covers the npm packages, their launcher and how they are published.
- [Cargo](cargo.mara.md) covers `dev-cargo`, its version, publish and init commands for Rust crates.
- [Adapters](adapters.mara.md) covers external programs that supply language knowledge, and extensions that add subcommands.
- [Decisions](decisions.mara.md) covers architecture and risks that span topics.
