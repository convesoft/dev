# Cargo

`dev-cargo` reads and sets the version of Rust crates, publishes them to crates.io and sets up Trusted Publishing with GitHub Actions. It is a static program written in Blood, beside `dev-npm`. It uses the code of `dev`, and `dev` knows nothing about Cargo.

Three npm packages share the version of `dev`:

| Package | Content |
| --- | --- |
| `@convesoft/dev-cargo-linux-x64` | The static program `dev-cargo` for x86-64 |
| `@convesoft/dev-cargo-linux-arm64` | The static program `dev-cargo` for ARM64 |
| `@convesoft/dev-cargo` | The install script that puts the program in place |

```sh
dev cargo version                     # prints the version of the package or workspace here
dev cargo version 0.5.0               # writes it to Cargo.toml, workspace deps and Cargo.lock
dev cargo publish --dry-run           # checks what would go up to crates.io
dev cargo publish                     # publishes the crates that crates.io does not have yet
dev cargo init --dry-run              # shows the crates to create and the workflow to connect
dev cargo init                        # creates missing crates and connects Trusted Publishing
```

Known limits of `version`: dependencies replaced by `[patch]` when `Cargo.lock` resolved a newer registry version, `[patch.<git-url>]` or index-URL keys, and bumping a local crate to the exact version of a same-named registry crate already in `Cargo.lock` are tracked as follow-up issues (`dev-h51jk8`, `dev-q74vex`, `dev-50gqbb`).

A repository declares the workflow that publishes to crates.io in `dev.toml` at the repository root:

```toml
[extension.cargo]
workflow = "release.yml"
environment = "release"               # only if the workflow uses one
```

In a monorepo with projects, `[extension.cargo]` belongs only in the root `dev.toml` and applies to project folders as well. At the root of a repository without a `Cargo.toml` there, `dev cargo init` names the project folders that contain a `Cargo.toml`.

Inside a Cargo workspace where a member has its own release in `dev.toml` (a `[release]` table with a different `tag`), `dev-cargo version` and `dev-cargo publish` leave out workspace members that belong to another release. A member belongs to the project with the nearest `dev.toml` above it, and must declare a version of its own rather than `version.workspace = true`. Writing a version updates `Cargo.lock` at the workspace root; for crates belonging to another release that depend on the bumped crate by path and version, `dev-cargo version` updates their requirement only when Cargo could not otherwise resolve the workspace (such as an exact pin or a breaking bump), leaving compatible requirements unchanged. When a crate in one release depends on an unpublished version from another release, order those releases with `needs` on the publish task in `dev.toml`; `dev-cargo` does not order across releases itself.

In GitHub Actions, `rust-lang/crates-io-auth-action` exchanges the workflow's OIDC token for a short-lived Cargo token and exports `CARGO_REGISTRY_TOKEN`. `dev-cargo` gets no token itself:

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

`dev-cargo` asks the crates.io sparse index (`https://index.crates.io/`) through `curl` to find out whether a crate or version already exists. `GET /api/v1/crates/{name}` drops its version list from 2027-02-01, so the sparse index is the durable source.

To create missing crates and connect Trusted Publishing for the first time, crates.io requires an API token with the scopes `publish-new` and `trusted-publishing`. Revoke the token after `dev cargo init` finishes.

## Requirements

---

<a id="01MAWT83DFQYFPKM3KW9CH1283"></a>

## Read Cargo settings from dev.toml

| Type | Requirement |
| --- | --- |
| ID | REQ-CARGO-SETTINGS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`dev-cargo` reads the table `[extension.cargo]` in the `dev.toml` at the root of the repository around the current directory. Its optional keys are `workflow`, a file name ending in `.yml` or `.yaml` without `/`, and `environment`, the name of an environment on GitHub. In a repository with projects, `workflow` and `environment` belong only in the root `dev.toml` and apply to project folders as well; placing them in a project's `dev.toml` is an error that names the place. Any other key or invalid value is an error that names the place. Without projects, the rest of `dev.toml` can be of a newer `dev`, so only its TOML and `format` have to be valid. `version` and `publish` work without `[extension.cargo]` or `dev.toml`, and still refuse wrong keys there.

---

<a id="01MAWT83H5XHV1CMG0JBKAV8RT"></a>

## Read and write the version in Cargo.toml and Cargo.lock

| Type | Requirement |
| --- | --- |
| ID | REQ-CARGO-VERSION |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev-cargo version` prints the version of the package or workspace in the current directory. `dev-cargo version VERSION` writes `VERSION` to `Cargo.toml`, updates the version in dependencies between crates of that release where `Cargo.toml` names one, and updates `Cargo.lock` at the workspace root if one exists. When a Cargo workspace contains members that belong to another release (a project whose nearest `dev.toml` above the member sets a `[release]` `tag` differing from the one applying to the current folder), `version` leaves those members out of its read and write scope, refuses an excluded member that inherits `version.workspace = true`, and updates path-and-version dependency requirements in manifests of another release only when Cargo could not otherwise resolve the workspace. It keeps comments, formatting and all other entries unchanged, works offline without a registry cache, creates no commit and no tag, and runs no build script. It refuses a missing `Cargo.toml`, an invalid or build-metadata version, disagreeing versions within the current release on read, or writing to a member whose version is inherited from a parent workspace.

---

<a id="01MAWT83S4ZKVQVZZ5TGFE0T3M"></a>

## Publish Cargo crates in a repeatable way

| Type | Requirement |
| --- | --- |
| ID | REQ-CARGO-PUBLISH |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev-cargo publish [VERSION] [--dry-run]` publishes the publishable crates of the package or workspace in the current directory to crates.io, leaving out workspace members that belong to another release (whose nearest `dev.toml` sets a different `[release]` `tag`). It skips crates with `publish = false` or restricted to other registries. Before uploading anything, it checks the crates.io sparse index for every publishable crate in scope, retrying transient failures, without using a stale cache, and fails if a crate version disagrees with `VERSION` or `DEV_VERSION`. It skips crates that crates.io already has in that version, passes the remaining crates to `cargo publish` so Cargo orders them by their dependencies, stops cleanly on signals, and publishes nothing with `--dry-run`. Cross-release publish order comes from `needs` in `dev.toml`, not from `dev-cargo`.

---

<a id="01MAWT83YSVP0C4RY180G0JKKS"></a>

## Set up Cargo crates and Trusted Publishing with one command

| Type | Requirement |
| --- | --- |
| ID | REQ-CARGO-INIT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev-cargo init [--dry-run]` creates each publishable crate of the package or workspace in the current directory that crates.io lacks, and connects the workflow and environment in `[extension.cargo]` of the root `dev.toml` to the repository on github.com to which the remote `origin` leads. The workflow file must exist in `.github/workflows`. At the root of a repository without a `Cargo.toml` there, it names the project folders that have a `Cargo.toml` so the user knows where to call it. It checks the registry before asking, shows the plan and asks once on a terminal unless `--dry-run`. A missing crate is created from a temporary minimal `0.0.0` placeholder without modifying the repository. Rate limits stop cleanly or wait and explain how to continue, and repeating `init` finishes only what is left without duplicating an existing matching publisher.

---

<a id="01MAWT8447XGCZMT2AMTTBR6ED"></a>

## Handle Cargo tokens without exposing them

| Type | Requirement |
| --- | --- |
| ID | REQ-CARGO-TOKEN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev-cargo` never prompts for a token, prints a token, stores a token or places a token in command-line arguments. `publish` and the placeholder publish of `init` use Cargo's own login. For connecting Trusted Publishing, `init` reads `CARGO_REGISTRY_TOKEN` or Cargo's credentials file and sends the token to `curl` only through standard input. When no token is found or crates.io refuses the token, `init` prints the settings URL and the exact values to enter for each remaining crate.

---

## Decisions

---

<a id="01MAWT8483E8VH9895PF604W1X"></a>

## Version and publish Cargo crates with a program of its own

| Type | Decision |
| --- | --- |
| ID | ADR-CARGO-EXTENSION |
| Status | Accepted |
| Justifies | [REQ-CARGO-SETTINGS](#01MAWT83DFQYFPKM3KW9CH1283) |
| Justifies | [REQ-CARGO-VERSION](#01MAWT83H5XHV1CMG0JBKAV8RT) |
| Justifies | [REQ-CARGO-PUBLISH](#01MAWT83S4ZKVQVZZ5TGFE0T3M) |
| Justifies | [REQ-CARGO-INIT](#01MAWT83YSVP0C4RY180G0JKKS) |

The npm package `@convesoft/dev-cargo` installs the static Blood program `dev-cargo` beside `dev-npm`. It uses the code of `dev` to read `dev.toml`, inspect Git remotes and manage child processes, while `dev` itself knows nothing about Cargo. Rejected: Cargo support inside `dev`; shell scripts copied into each Rust repository.

---

<a id="01MAWT84BJ2MTHJVKTGGNVXM39"></a>

## Edit Cargo.toml and Cargo.lock offline with a lossless TOML parser

| Type | Decision |
| --- | --- |
| ID | ADR-CARGO-TOML-EDIT |
| Status | Accepted |
| Justifies | [REQ-CARGO-VERSION](#01MAWT83H5XHV1CMG0JBKAV8RT) |

`dev-cargo version` uses `cargo metadata --no-deps --format-version 1` to resolve workspace members, globs and excludes offline, and edits `Cargo.toml` and `Cargo.lock` directly through Blood's lossless TOML CST so comments, key order and external lock entries stay intact without requiring network access or a populated Cargo registry cache. Rejected: `cargo update --workspace --offline`, which fails when external crates are not cached locally; `cargo set-version` from `cargo-edit`, which requires an extra tool.

---

<a id="01MAWT84EPD28F4C5BW0CB9FBK"></a>

## Query crates.io versions through the sparse index with curl

| Type | Decision |
| --- | --- |
| ID | ADR-CARGO-SPARSE-INDEX |
| Status | Accepted |
| Justifies | [REQ-CARGO-PUBLISH](#01MAWT83S4ZKVQVZZ5TGFE0T3M) |
| Justifies | [REQ-CARGO-INIT](#01MAWT83YSVP0C4RY180G0JKKS) |

`dev-cargo` checks existing crates and versions against the crates.io sparse index (`https://index.crates.io/`) using `curl`, because `GET /api/v1/crates/{name}` drops version lists from 2027-02-01 and `curl` provides audited TLS, system CA certificates and proxy support. Rejected: Blood's `pkg/tls`, which is unaudited; parsing `cargo search` output, which is fuzzy and truncated.

---

<a id="01MAWT84GR5JXY6C389XHWQ5JK"></a>

## Bootstrap missing crates with a 0.0.0 placeholder and connect via the API

| Type | Decision |
| --- | --- |
| ID | ADR-CARGO-INIT-PLACEHOLDER |
| Status | Accepted |
| Justifies | [REQ-CARGO-INIT](#01MAWT83YSVP0C4RY180G0JKKS) |
| Justifies | [REQ-CARGO-TOKEN](#01MAWT8447XGCZMT2AMTTBR6ED) |

crates.io requires a crate to exist before configuring Trusted Publishing, and Cargo has no subcommand to manage Trusted Publishing. `dev-cargo init` publishes a minimal `0.0.0` placeholder crate from a private temporary directory through `cargo publish` and then calls `GET` and `POST /api/v1/trusted_publishing/github_configs` through `curl` with the token passed only over standard input. Rejected: modifying the user's checkout for the placeholder; passing tokens in command arguments or temporary files.
