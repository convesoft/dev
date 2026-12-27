---
title: "Add dev cargo: version, publish and init"
status: draft
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-j866ph
created_at: 2026-12-27T19:53:29Z
---

Goal: a Cargo repository releases with `dev`, also to crates.io, and has no scripts for that.

The operator put all three commands into version 0.5 on 2026-12-27, so that nobody has to come back to this. mara needs `version`. `publish` and `init` get their first real use in ripple later (dev-mzw8fr), so until then only tests cover them.

## Direction

A program `dev-cargo`, beside `dev-npm` and with the same rules: it uses the code of `dev`, and `dev` knows nothing about Cargo.

- [ ] `version` prints the version, or writes the given one to `Cargo.toml` and `Cargo.lock`. It means the package or workspace of the folder where it runs, so that a project can have a version of its own (dev-ttdw0d)
- [ ] `version` also raises the version in dependencies between crates of the workspace, where `Cargo.toml` names one
- [ ] `publish` leaves out each crate that the registry already has in this version, and gives the rest to `cargo publish`, which orders them by their dependencies. It leaves out crates with `publish = false`
- [ ] `init` publishes a crate that crates.io lacks for the first time, and connects the workflow and the environment of the repository through the API of crates.io. It shows what it will do and asks once, as `dev npm init` does
- [ ] `[extension.cargo]` holds `workflow` and `environment`
- [ ] The documentation shows the workflow with `rust-lang/crates-io-auth-action`. `dev-cargo` gets no token itself

`publish` and `init` need `thermo-nuclear-review`, because nobody can take back a published version. The program needs packages on npm of its own, as AGENTS.md says for a new one.

To settle when it starts:

- [ ] What `init` publishes first. npm got an unusable version for this, but a name on crates.io stays, and an empty crate can break its rules. The first real version may be better
- [ ] How the user gives the token to `init`. It must have the right to publish a new crate and to set Trusted Publishing, and `dev-cargo` must not store or print it

Write the requirements when this starts.

## Checked on 2026-12-27

In the source and the documentation of Cargo and crates.io. Nothing was published.

- `cargo publish --workspace` orders the crates by their dependencies. It stops with an error if one version already exists.
- Trusted Publishing needs a crate that exists. The first publish needs a token. Later tokens last 30 minutes.
- `POST /api/v1/trusted_publishing/github_configs` accepts an API token with the scope `trusted-publishing`, and refuses tokens of the old kind without scopes.
- From 2027-02-01, `GET /api/v1/crates/{name}` no longer returns the versions. Ask the sparse index in place of it.

## Not needed

- `pack`: `cargo publish` packs and builds what it packed.
- `verify`: the same build is the check. A crate has no files for each platform.
- Clients, launchers and tags such as `latest`: Cargo has none.
