---
title: Refuse a prerelease that is lower than the last one
status: done
type: bug
parent: dev-bx7y99
discovered_from: dev-922h16
created_at: 2026-12-27T17:49:37Z
closed_at: 2026-12-27T21:17:06Z
---

Goal: `--pre` never plans a version below one that the current commit already contains, and the documentation says which labels work.

Found with `dev` 0.4.0 on 2026-12-27 in a scratch repository at 1.0.0 with one `feat` commit. After the tag `v1.1.0-rc.1`, `dev release plan --pre beta` gives a beta of 1.1.0, and after `v1.1.0-beta.1`, `--pre alpha` gives an alpha. Both are lower by semantic versioning. `--version` refuses such versions already (REQ-RELEASE-OVERRIDE).

- [x] REQ-RELEASE-OVERRIDE says that `--pre` refuses a version that is not higher than each release and prerelease that the current commit contains
- [x] `next` in `dev/version.blood` refuses it, with a message that names both versions
- [x] A test covers beta after rc, and that alpha, beta, rc and the stable version in this order still work
- [x] The requirement and the help say that a label holds letters, digits and hyphens, such as `alpha`, `beta` or `rc`, that each label counts on its own, and that npm gets each of them as `next`

A tag of its own on npm for each label is not planned until someone needs it.

## Summary of Changes

`--pre` now refuses a version that is not higher than the highest one that the current commit contains, with the same message as `--version`. After `v1.1.0-rc.1`, `--pre beta` says "version 1.1.0-beta.1 is not higher than 1.1.0-rc.1, which the current commit contains". Both options share the function `check_higher` in `dev/version.blood`. REQ-RELEASE-OVERRIDE and `dev release --help` describe the labels.

Proof: "a prerelease is never lower than a version that the current commit contains" in `dev/version_tests.blood` and the case `--pre beta` in `test_version_and_prerelease_of_the_caller` fail without the change and pass with it. "alpha, beta, rc and the release follow each other" passes with and without it. `dev test` (365 passed, 0 not run), `dev check` and `dev check --variant assumptions` pass.

An existing test had the tags `1.1.0-rc.x` and `1.1.0-rc.7.1` on the current commit and expected `1.1.0-rc.1`, which is lower than both. These tags are now on another commit there, so the test still shows that they do not count as numbers. The new test shows that `1.1.0-rc.x` on the current commit is refused.

Ruled out:

- Comparing with the tags on other commits. `--version` does not do it, and a release from another branch would block this one.
- Naming the first contained version that is not lower. The message names the highest one, because the next attempt must be higher than that.
- A fixed list of labels. Semantic versioning orders any label.
