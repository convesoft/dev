---
title: Pack with pnpm when it is the client
status: done
type: feature
parent: dev-bx7y99
created_at: 2026-12-27T21:04:33Z
closed_at: 2026-12-27T21:31:14Z
---

Goal: with `client = "pnpm"`, `dev npm pack` needs no npm, and a package of a pnpm workspace can depend on another one with `workspace:*`.

Items: REQ-NPM-PACK-PNPM, ADR-NPM-PACK-PNPM. The operator put this into version 0.5 on 2026-12-27. It does not depend on projects, so it can be built at any time.

ADR-NPM-PACK lets npm pack for both clients, because pnpm writes `package.json` anew and the tarballs then differ. That matters only if a repository changes its client in the middle of a release and packs again.

- [x] `pack` calls `pnpm pack` with `client = "pnpm"`, also to list the files for `from`
- [x] The comparison with the source accepts a `package.json` with other spaces and order, and the changes that pnpm makes on purpose. Any other difference is still an error
- [x] REQ-NPM-PACK-CHECKS no longer refuses `workspace:` with pnpm. It still refuses it with npm, and a path such as `../other` with both
- [x] A dependency on another package of the repository gets the version of this release, also if `package.json` there has another version
- [x] pnpm and npm choose the same files for a library, with `files`, `.npmignore` and a package in a workspace. Name each difference in the documentation
- [x] No setting of the user changes the result, as with npm
- [x] Tests run without npm and Node on `PATH`
- [x] REQ-NPM-CLIENT, REQ-NPM-PACK and ADR-NPM-PACK say the same as the code

`init` still needs npm. This makes what a release publishes, so it gets `thermo-nuclear-review`.

## Tried

pnpm 12.30.1 on 2026-12-27, without npm and Node on `PATH`:

- Two calls of `pnpm pack` with the same input gave the same bytes.
- pnpm removed `packageManager` and the script `prepublishOnly`, and moved `main` out of `publishConfig`.
- Formatting `package.json` in advance does not help. pnpm changed the file again when it packed its own output.

## Summary of Changes

With `client = "pnpm"`, `dev npm pack` calls only pnpm. A dry run in the folder of `from` names the files and shows the `package.json` that pnpm would publish. `pack` accepts only the known changes in it, sets the version of the release for each `workspace:` dependency on a declared package, and lets pnpm pack the result apart from the workspace. The tarball must then say exactly the same. The code is in `npm/pnpm.blood`.

Items: REQ-NPM-PACK-PNPM and ADR-NPM-PACK-PNPM are accepted. REQ-NPM-PACK, REQ-NPM-PACK-CHECKS, REQ-NPM-CLIENT and ADR-NPM-PACK say the same as the code. `docs/npm.mara.md` has the tables of what pnpm changes and which files it chooses.

Decisions:

- `pack` needs pnpm 12.23.0, the first one that shows the converted `package.json`. The other commands still need 12.1.0.
- `workspace:` on a package that `dev.toml` does not declare is an error, except in `devDependencies`. So are `workspace:^1.0.0` and `workspace:../other`.
- `directory` and `name` in `publishConfig` are errors, because pnpm would pack another folder or name.
- Links stay out of the package, as with npm.
- The pnpm on the PATH packs, not the one in `packageManager`.

Proof:

- `dev test`, `dev check` and `dev check --variant assumptions` pass.
- Without the change, 8 of the 9 new tests failed, because npm was not on the PATH. The ninth compares the files of both clients, and now also checks which client packed.
- The tests with the real pnpm pass with 12.23.0, 12.25.1, 12.27.0, 12.30.1 and 12.31.0.
- With npm 11.21, the old and the new program made the same four tarballs, byte for byte.

Ruled out:

- pnpm 12.1.0 for `pack`: it shows no `package.json`, needs an installation for `workspace:`, and drops the right to execute a program.
- `--ignore-scripts`: `pnpm pack` 12.1.0 refuses it. `--config.ignore-scripts=true` works in each tried version.
- One fixed `package.json` to compare with: pnpm 12.31 writes `repository` in another form than those before.

Untried: a real publication of these tarballs on npm.
