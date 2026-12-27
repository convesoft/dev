# dev-cargo

Reads and sets the version of Rust crates and workspaces, and publishes them to crates.io. It is a static program for Linux on x86-64 and ARM64, and needs `cargo` and `curl`. Publishing multiple crates in one workspace needs Cargo 1.90 or later.

```sh
npm install -g --allow-scripts=@convesoft/dev-cargo @convesoft/dev-cargo@VERSION
pnpm add -g --allow-build=@convesoft/dev-cargo @convesoft/dev-cargo@VERSION       # the same with pnpm
```

Replace `VERSION` with a fixed version, because the program runs where the right to publish is. An install script puts the program in place. Without the permission in these commands, `dev-cargo` only says that the script did not run, and exits with 127. npm needs the permission again for each update.

```sh
dev-cargo version              # prints the version of the package or workspace in this directory
dev-cargo version 1.2.3        # writes it to Cargo.toml, workspace dependencies and Cargo.lock
dev-cargo publish --dry-run    # checks crates.io and runs cargo publish --dry-run
dev-cargo publish              # publishes the crates that crates.io does not have yet
```

With [`dev`](https://github.com/convesoft/dev), run it as `dev cargo version` and `dev cargo publish`.

## Version

- Works on a single crate or a Cargo workspace in the current directory.
- Updates `[workspace.package].version`, member `[package].version` fields that are not inherited from the workspace, internal path dependencies between workspace crates where `Cargo.toml` names a version, and `Cargo.lock` if one exists.
- Preserves comments, formatting and all other entries in `Cargo.toml` and `Cargo.lock`, works offline, creates no commit or tag, and runs no build script.
- Known limits: `[patch.<git-url>]` and index-URL patch keys are not rewritten automatically. A `[patch]` dependency locked to a newer registry version, or bumping a local crate to the exact version of a same-named registry crate already in `Cargo.lock`, can rewrite an external dependency pin or lock entry incorrectly and require manual repair.

## Publish

- Skips crates with `publish = false` or restricted to other registries.
- Checks the crates.io sparse index (`https://index.crates.io/`) for every publishable crate before uploading anything, retrying transient errors without using a stale cache.
- Skips crates that crates.io already has in their current version (including yanked versions), so a stopped release can be repeated safely.
- Passes the remaining crates together to `cargo publish --registry crates-io`, so Cargo orders them by their dependencies and verifies each before uploading.
- If a `VERSION` argument or `DEV_VERSION` is given, every publishable crate must have that exact version before anything runs.
- `dev-cargo` gets no token itself. In GitHub Actions, obtain a short-lived token with `rust-lang/crates-io-auth-action`:

```yaml
permissions:
  id-token: write

steps:
  - uses: rust-lang/crates-io-auth-action@v1
    id: crates-auth
  - run: dev cargo publish
    env:
      CARGO_REGISTRY_TOKEN: ${{ steps.crates-auth.outputs.token }}
```

## Settings in dev.toml

`version` and `publish` need no settings in `dev.toml`. A repository can declare its publishing workflow for `dev-cargo`:

```toml
[extension.cargo]
workflow = "release.yml"
environment = "release"                  # only if the workflow uses one
```
