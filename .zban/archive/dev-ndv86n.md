---
title: "Add dev cargo: version, publish and init"
status: done
type: feature
parent: dev-bx7y99
created_at: 2026-12-27T19:53:29Z
closed_at: 2026-12-28T00:12:12Z
---

Goal: a Cargo repository releases with `dev`, also to crates.io, and has no scripts for that.

The operator put all three commands into version 0.5 on 2026-12-27, so that nobody has to come back to this. mara needs `version`. `publish` and `init` get their first real use in ripple later (dev-mzw8fr), so until then only tests cover them.

## Direction

A program `dev-cargo`, beside `dev-npm` and with the same rules: it uses the code of `dev`, and `dev` knows nothing about Cargo.

- [x] `version` prints the version, or writes the given one to `Cargo.toml` and `Cargo.lock`. It means the package or workspace of the folder where it runs, so that a project can have a version of its own (dev-ttdw0d)
- [x] `version` also raises the version in dependencies between crates of the workspace, where `Cargo.toml` names one
- [x] `publish` leaves out each crate that the registry already has in this version, and gives the rest to `cargo publish`, which orders them by their dependencies. It leaves out crates with `publish = false`
- [x] `init` publishes a crate that crates.io lacks for the first time, and connects the workflow and the environment of the repository through the API of crates.io. It shows what it will do and asks once, as `dev npm init` does
- [x] `[extension.cargo]` holds `workflow` and `environment`
- [x] The documentation shows the workflow with `rust-lang/crates-io-auth-action`. `dev-cargo` gets no token itself

`publish` and `init` need `thermo-nuclear-review`, because nobody can take back a published version. The program needs packages on npm of its own, as AGENTS.md says for a new one.

## How init works

- [x] A crate that crates.io lacks gets the version 0.0.0 with a short text and the link to the repository. The first real version then comes from the workflow, as on npm
- [x] crates.io limits how many new crates one user can create in a short time. `init` waits or says how to continue, and a second run does only what is left
- [x] `cargo publish` uses the login of Cargo itself, so `dev-cargo` needs no token for it
- [x] Cargo has no command that connects a workflow, and none that hands out its token. For this one request, `dev-cargo` reads `CARGO_REGISTRY_TOKEN` or the file where `cargo login` keeps the token. It never asks for a token, prints it, stores it or puts it into the words of a command
- [x] If it finds no token, such as with a keychain, or the token lacks the right, it prints the link to the settings of each crate and what to enter there
- [x] The documentation says which rights the token needs, `publish-new` and `trusted-publishing`, and to revoke it afterwards

Write the requirements when this starts.

## Checked on 2026-12-27

In the source and the documentation of Cargo and crates.io. Nothing was published.

- `cargo publish --workspace` orders the crates by their dependencies. It stops with an error if one version already exists.
- Trusted Publishing needs a crate that exists. The first publish needs a token. Later tokens last 30 minutes.
- `POST /api/v1/trusted_publishing/github_configs` accepts an API token with the scope `trusted-publishing`, and refuses tokens of the old kind without scopes.
- From 2027-02-01, `GET /api/v1/crates/{name}` no longer returns the versions. Ask the sparse index in place of it.

How others publish a new crate, also checked on 2026-12-27:

- Astral has a tool that publishes 0.0.0 as a placeholder and then connects the workflow, in `astral-sh/crates-policies`. `ruff_linter` started that way.
- `bearcove/vox` does the same with a stub 0.1.0. `kunobi-ninja/kache` and `Nimblesite/lspkit` publish the real first version by hand, and then connect the workflow with a script.
- These scripts take the token from a variable, or from the file of `cargo login`.
- A thread on internals.rust-lang.org of November 2026 asks for a first publish without a token, as PyPI has it. An answer there says that it is wanted, but nobody works on it.

## Not needed

- `pack`: `cargo publish` packs and builds what it packed.
- `verify`: the same build is the check. A crate has no files for each platform.
- Clients, launchers and tags such as `latest`: Cargo has none.

## Summary of Changes

Implemented `dev-cargo` across three PRs:
- PR #83: `dev-cargo version`, `[extension.cargo]` settings, `docs/cargo.mara.md`, `cargo/package/README.md`, `@convesoft/dev-cargo` npm package declaration and release scripts/workflow updates (`scripts/build.sh`, `scripts/version.sh`, `.github/workflows/release.yml`, `dev/tests/run.py`, `dev/tests/test_npm.py`).
- PR #85: `dev-cargo publish [VERSION] [--dry-run]` querying the crates.io sparse index via `curl` with retry, build-metadata normalization, raw-byte HTTP status parsing, strict `DEV_VERSION` validation, and token isolation.
- PR #87 (`feat/dev-cargo-init`): `dev-cargo init [--dry-run]` publishing minimal `0.0.0` placeholders from a private `0700` temp directory via `cargo publish`, connecting GitHub Trusted Publishing via `GET`/`POST /api/v1/trusted_publishing/github_configs` with the token sent to `curl --config -` over an anonymous `memfd` stdin only, strict crates.io preflight validation, secret redaction in diagnostics, rate-limit resumption, conflict preservation, and manual settings fallback.

Tried & ruled out:
- `cargo update --workspace --offline` for `Cargo.lock`: fails offline when external dependencies are not cached locally; replaced with lossless TOML CST editing.
- Blood `pkg/tls` for crates.io HTTPS: unaudited; replaced with `curl --disable` and anonymous `memfd` stdin for auth headers.

Touched Mara IDs: REQ-CARGO-SETTINGS, REQ-CARGO-VERSION, REQ-CARGO-PUBLISH, REQ-CARGO-INIT, REQ-CARGO-TOKEN, ADR-CARGO-EXTENSION, ADR-CARGO-TOML-EDIT, ADR-CARGO-SPARSE-INDEX, ADR-CARGO-INIT-PLACEHOLDER (all accepted).

Follow-ups filed: dev-3m353h (`dev-j866ph` extension task/version hook), dev-bejvxm (document `cargo` prerequisite), dev-h51jk8, dev-q74vex, dev-50gqbb (`version` edge cases).

Proof:
- `blood test cargo/`: 16 passed, 0 failed.
- `dev check --variant assumptions`: 0 errors, 0 warnings (`zban check` clean).
- `dev check`: `ok: check`, `ok: 0 lint findings`.
- `dev build && DEV="$PWD/dist/dev" dev test test_cargo_init test_cargo_publish test_cargo_version`: 16 passed, 0 failed, 0 skipped.
- Mara `verification-changes` and `test-changes`: `complete`, 0 losses.
