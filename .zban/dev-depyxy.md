---
title: Describe the same Clang and linker that Blood picks
status: todo
type: bug
priority: low
discovered_from: dev-rf9n9q
created_at: 2027-01-02T15:33:19Z
---

The last review of #135 found cases where `dev-blood.inputs-v1` names another tool than Blood 0.0.28 uses. An update of the real tool then keeps the old pass.

- Without `BLOOD_CC`, Blood prefers `clang-N` over `clang` in the same PATH folder. The helper asks `clang`. This is older than #135.
- `ld.lld-N` beside a `BLOOD_CC` whose folder is not on PATH is not named.
- A C compiler named like `clang_log` passes as Clang, but Blood links with GNU ld then.
- With a relative entry on PATH, the version and the path can belong to two compilers.

- [ ] Resolve the compiler once, in the order of Blood, and use that path for every question.
- [ ] Name the versioned linker beside it, and decline names that Blood does not take for Clang.
- [ ] Cover each case in `test_blood_extension`.
