---
title: Refuse a prerelease that is lower than the last one
status: draft
type: bug
parent: dev-bx7y99
discovered_from: dev-922h16
created_at: 2026-12-27T17:49:37Z
---

Goal: `--pre` never plans a version below one that the current commit already contains, and the documentation says which labels work.

Found with `dev` 0.4.0 on 2026-12-27 in a scratch repository at 1.0.0 with one `feat` commit. After the tag `v1.1.0-rc.1`, `dev release plan --pre beta` gives a beta of 1.1.0, and after `v1.1.0-beta.1`, `--pre alpha` gives an alpha. Both are lower by semantic versioning. `--version` refuses such versions already (REQ-RELEASE-OVERRIDE).

- [ ] REQ-RELEASE-OVERRIDE says that `--pre` refuses a version that is not higher than each release and prerelease that the current commit contains
- [ ] `next` in `dev/version.blood` refuses it, with a message that names both versions
- [ ] A test covers beta after rc, and that alpha, beta, rc and the stable version in this order still work
- [ ] The requirement and the help say that a label holds letters, digits and hyphens, such as `alpha`, `beta` or `rc`, that each label counts on its own, and that npm gets each of them as `next`

A tag of its own on npm for each label is not planned until someone needs it.
