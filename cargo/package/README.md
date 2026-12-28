# dev-cargo

Reads and sets the version of Rust crates and workspaces, publishes them to crates.io, and sets up Trusted Publishing with GitHub Actions. It is a static program for Linux on x86-64 and ARM64, and needs `cargo`, `curl` and, in a Git repository, `git`. Publishing multiple crates in one workspace needs Cargo 1.90 or later.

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
dev-cargo init --dry-run       # shows missing crates to create and the workflow to connect
dev-cargo init                 # creates missing crates and connects Trusted Publishing
```

With [`dev`](https://github.com/convesoft/dev), run them as `dev cargo version`, `dev cargo publish`, and `dev cargo init`.

## Version

- Works on a single crate or a Cargo workspace in the current directory.
- Updates `[workspace.package].version`, member `[package].version` fields that are not inherited from the workspace, internal path dependencies between workspace crates where `Cargo.toml` names a version, and `Cargo.lock` at the workspace root if one exists.
- In a Cargo workspace where a member belongs to another release (a project whose nearest `dev.toml` sets a different `[release]` `tag`), `version` leaves that member out of its read and write scope. A member with its own release must declare its own `version` rather than `version.workspace = true`. When bumping a crate, path-and-version dependency requirements in manifests of another release are updated only when Cargo could not otherwise resolve the workspace (for example an exact pin or a breaking bump), leaving compatible requirements untouched.
- Preserves comments, formatting and all other entries in `Cargo.toml` and `Cargo.lock`, works offline, creates no commit or tag, and runs no build script.
- Known limits: `[patch.<git-url>]` and index-URL patch keys are not rewritten automatically. A `[patch]` dependency locked to a newer registry version, or bumping a local crate to the exact version of a same-named registry crate already in `Cargo.lock`, can rewrite an external dependency pin or lock entry incorrectly and require manual repair.

## Publish

- Skips crates with `publish = false`, restricted to other registries, or belonging to another release in `dev.toml`.
- When a crate in one release depends on an unpublished version of a crate in another release, declare that publish order with `needs` on the publish task in `dev.toml`; `dev-cargo` does not order across releases itself.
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

## Set up Trusted Publishing

Declare the GitHub Actions workflow (and optional environment) in `dev.toml` at the repository root (in a monorepo with projects, `[extension.cargo]` belongs only in the root `dev.toml` and applies to project folders as well):

```toml
[extension.cargo]
workflow = "release.yml"
environment = "release"                  # only if the workflow uses one
```

Then run `dev cargo init`, or `dev cargo init --dry-run` to inspect the plan without a terminal or token. At the root of a repository without a `Cargo.toml` there, `dev cargo init` names the project folders that contain a `Cargo.toml`.

- crates.io requires a crate to exist before configuring Trusted Publishing. Create a temporary API token at `https://crates.io/settings/tokens` with the scopes `publish-new` and `trusted-publishing`, and either pass it in `CARGO_REGISTRY_TOKEN` or log in with `cargo login`.
- For each publishable crate that crates.io lacks, `dev cargo init` publishes a minimal `0.0.0` placeholder from a private temporary directory without modifying your repository. The first real release replaces it.
- Then it connects the declared workflow and environment to each crate through the crates.io Trusted Publishing API. The token is never prompted for, printed, stored or passed in command-line arguments; it is sent to `curl` only over standard input.
- If no token is found (for example when Cargo uses an OS keychain) or the token lacks the `trusted-publishing` scope, `dev cargo init` prints the crates.io settings URL and the exact values to enter for each crate.
- If crates.io rate-limits new crate creation, `dev cargo init` stops creating further crates, connects those that are ready, and tells you to run `dev cargo init` again after the cooldown to finish the rest.
- It never overwrites another existing Trusted Publisher on a crate, and repeating it skips crates that already exist and match.
- Revoke the temporary crates.io API token at `https://crates.io/settings/tokens` once `dev cargo init` finishes.
