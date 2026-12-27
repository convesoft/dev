# dev-cargo

Reads and sets the version of Rust crates and workspaces. It is a static program for Linux on x86-64 and ARM64, and needs `cargo`.

```sh
npm install -g --allow-scripts=@convesoft/dev-cargo @convesoft/dev-cargo@VERSION
pnpm add -g --allow-build=@convesoft/dev-cargo @convesoft/dev-cargo@VERSION       # the same with pnpm
```

Replace `VERSION` with a fixed version, because the program runs where the right to publish is. An install script puts the program in place. Without the permission in these commands, `dev-cargo` only says that the script did not run, and exits with 127. npm needs the permission again for each update.

```sh
dev-cargo version         # prints the version of the package or workspace in this directory
dev-cargo version 1.2.3   # writes it to Cargo.toml, workspace dependencies and Cargo.lock
```

With [`dev`](https://github.com/convesoft/dev), run it as `dev cargo version`.

- Works on a single crate or a Cargo workspace in the current directory.
- Updates `[workspace.package].version`, member `[package].version` fields that are not inherited from the workspace, internal path dependencies between workspace crates where `Cargo.toml` names a version, and `Cargo.lock` if one exists.
- Preserves comments, formatting and all other entries in `Cargo.toml` and `Cargo.lock`, works offline, creates no commit or tag, and runs no build script.

## Settings in dev.toml

`version` needs no settings in `dev.toml`. A repository can declare its publishing workflow for `dev-cargo`:

```toml
[extension.cargo]
workflow = "release.yml"
environment = "release"                  # only if the workflow uses one
```
