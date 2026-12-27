---
title: Pack with pnpm when it is the client
status: draft
type: feature
parent: dev-bx7y99
created_at: 2026-12-27T21:04:33Z
---

Goal: with `client = "pnpm"`, `dev npm pack` needs no npm, and a package of a pnpm workspace can depend on another one with `workspace:*`.

Items: REQ-NPM-PACK-PNPM, ADR-NPM-PACK-PNPM. The operator put this into version 0.5 on 2026-12-27. It does not depend on projects, so it can be built at any time.

ADR-NPM-PACK lets npm pack for both clients, because pnpm writes `package.json` anew and the tarballs then differ. That matters only if a repository changes its client in the middle of a release and packs again.

- [ ] `pack` calls `pnpm pack` with `client = "pnpm"`, also to list the files for `from`
- [ ] The comparison with the source accepts a `package.json` with other spaces and order, and the changes that pnpm makes on purpose. Any other difference is still an error
- [ ] REQ-NPM-PACK-CHECKS no longer refuses `workspace:` with pnpm. It still refuses it with npm, and a path such as `../other` with both
- [ ] A dependency on another package of the repository gets the version of this release, also if `package.json` there has another version
- [ ] pnpm and npm choose the same files for a library, with `files`, `.npmignore` and a package in a workspace. Name each difference in the documentation
- [ ] No setting of the user changes the result, as with npm
- [ ] Tests run without npm and Node on `PATH`
- [ ] REQ-NPM-CLIENT, REQ-NPM-PACK and ADR-NPM-PACK say the same as the code

`init` still needs npm. This makes what a release publishes, so it gets `thermo-nuclear-review`.

## Tried

pnpm 12.30.1 on 2026-12-27, without npm and Node on `PATH`:

- Two calls of `pnpm pack` with the same input gave the same bytes.
- pnpm removed `packageManager` and the script `prepublishOnly`, and moved `main` out of `publishConfig`.
- Formatting `package.json` in advance does not help. pnpm changed the file again when it packed its own output.
