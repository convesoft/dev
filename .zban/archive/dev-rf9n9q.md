---
title: Prove that a Blood change rebuilds only the affected programs
status: done
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-dp5cbn
  - dev-7rvfjb
created_at: 2027-01-01T20:45:37Z
closed_at: 2027-01-02T14:51:32Z
---

Pilot separate cache entries for `dev`, `dev-npm`, and `dev-cargo`. Preserve the existing bootstrap when the new extension is unavailable. Keep license collection, target selection, and version checks. Do not schedule simultaneous Blood commands in one checkout.

Propose REQ-BLOOD-REUSE. Check ADR-BUILD-ON-DEMAND and the existing release build contract.

- [x] Wait for dev-dp5cbn, dev-7rvfjb. Work in `scripts/build.sh`, build fixtures in `dev/tests/`, repository build tasks in `dev.toml`.
- [x] Give each binary its own result. Leave temporary build files and compiler internals out of the stored outputs.
- [x] **Unit.** Add `test_blood_reuse` for isolated npm and Cargo edits, shared dev edits, target and toolchain changes, and missing restored binaries. Verify license and notice files separately.
- [x] **Live.** Run `dev build` in linked disposable worktrees and `DEV=$PWD/dist/dev dev test` on restored binaries. Compare each warm result with a fresh build. Record the platform and execution counts.
- [x] **Work count.** Count Blood builds against the unsplit script. Expect three cold, zero unchanged, one for an edit confined to npm or cargo, and three for shared code or a compiler change.

## Summary of changes

Added REQ-BLOOD-REUSE. `dev build` calls one cached task for each of `dev`, `dev-npm` and `dev-cargo` if `dev` and `dev-blood` are on PATH, and builds all three itself otherwise. `dev-blood build --after-check` narrows a description to the package and its dependencies. The tasks need a check of the whole workspace first.

Measured before the design on Linux x86-64 with Blood 0.0.28: edits in unrelated members, also a type error, left the programs identical byte for byte. A syntax error there failed the build. So narrowing without the check was ruled out.

A static program also contains musl, which no tool version names. The helper now reads the objects and archives of musl and names the version of ld.lld.

At 43abfd0, `dev checks` passed 859 tests. Live run on the real programs in two linked worktrees, with musl-dev 1.2.5 of Debian unpacked in scratch: 3 builds cold (62 s), 0 unchanged and 0 in the linked worktree (0.24 s), 1 for an edit in npm or cargo, 3 for an edit in dev, 0 after reverting it. The unsplit script built 3 each time (1.6 s, with Blood's own cache warm). Warm and fresh programs and notices were identical. `DEV=$PWD/dist/dev scripts/test.sh` passed on restored programs. ARM64 runs in CI only, without the extension except in test_blood_reuse.

Review of 953686d found that the description missed the GCC runtime in static programs and could name another `ld.lld` than Blood takes, that `--after-check` was also removed as the value of another flag, and that the tests failed with a user's own `dev-blood` on PATH. The flag now counts only directly after `build`. All were fixed, and a real static build with musl was reused again.

The re-review of f69ffc7 found that a fixed list of runtime files missed symbolic links, files of compiler-rt and linkers behind a wrapper. So the helper now reads the link command that Clang prints with `-###`, with the flags that Blood 0.0.28 passed in a traced build. The tests use the real Clang and change each linked file through a symbolic link.
