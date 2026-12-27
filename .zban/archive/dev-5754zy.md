---
title: Pack a library at the top of its repository
status: done
type: feature
parent: dev-a5z5we
discovered_from: dev-7jxs8q
created_at: 2026-12-27T18:09:05Z
closed_at: 2026-12-27T18:58:28Z
---

`dev npm pack` refuses `from = "."`, so a library whose `package.json` is beside `dev.toml` cannot be packed. That is the usual place in a repository with one library.

- [x] `from = "."` packs what npm would pack from the folder of `dev.toml`
- [x] The tarballs and the temporary folder of `pack` never get into the package, also with DIRECTORY inside the repository
- [x] REQ-NPM-PACK, REQ-NPM-SETTINGS and `npm/dev-npm.md` say so


## Summary of Changes

`from = "."` packs the folder of `dev.toml`. `files`, `platform_files` and `program` still refuse it, also through a link.

- Tarballs of the declared packages in DIRECTORY are left out, because `pack` replaces them anyway and refusing would fail every second run. Another tarball there is refused, because it would be lost.
- A tarball of a declared package anywhere else in a package is refused, with its path. Leaving it out in silence would hide that the package holds less than npm says.
- Temporary folders that a killed run left are left out of `from`, and refused if `files` names them.
- With `workspaces=true` or `workspace=NAME` in `.npmrc`, `pack` refuses and says what to remove. With `include-workspace-root=true`, the list is that of the root package.

Proof on cd148bd:

- `dev check` and `dev check --variant assumptions`: pass.
- `dev test`: 516 tests in the source, 0 not run, 0 without a pass.
- The 16 tests of the class `Pack` pass with npm 10.9.11, 11.21.3 and 12.2.3.
- Seven mutations, each without one of the new checks or with another name for the temporary folder: at least one test fails for each.
- Comparison with the merge base 508d486: no lost check. It marks ADR-NPM-PACK for review, which only got a paragraph.

Tried and ruled out:

- `--workspaces=false` for the list. All three npm then list the root also with `workspaces=true`, but fail with `workspace=NAME`. The refusal covers both.
- Another prefix for the temporary folders. Blood already names them `.dev-npm.blood-tmp-*`, which is distinct enough, and a test fails if that changes.

Not covered: with TMPDIR inside a library without `files`, Node's own `node-compile-cache` there goes into the package, as with `npm pack`.
