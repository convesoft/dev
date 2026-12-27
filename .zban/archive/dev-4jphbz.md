---
title: Build and install the dev binary
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-ysa6z9
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-27T00:02:40Z
---

Goal: this machine has one installed `dev` that zban can call.

Items: ADR-BLOOD-BINARY, ADR-ONE-INSTALLED-VERSION.

## Tasks

- [x] Build an optimized binary and give it `dev --version`
- [x] Add a repeatable install step that replaces the binary atomically
- [x] Describe the installation in `README.md`

## Decided

- 0.1 supports Linux on x86-64. It is built and installed from the checkout to `~/.local/bin`, with no published release.

## Open question

- `dev --version` is not in the draft. Recommendation: add it, because CI needs a fixed version and a bug report needs to name one.

## Done when

- [x] `dev --version` works from another repository without Blood on `PATH`

## Result

- `scripts/install.sh [DIRECTORY]` builds an optimized binary and renames it into place, by default as `~/.local/bin/dev`. A failed build keeps the old binary.
- `dev --version` prints the version, as recommended.
- Proof: `scripts/test.sh`, 92 passed. `test_install.py` installs twice, once over a running `dev`, and starts the result with no Blood on PATH.

## Fixes after the review

- `scripts/install.sh` fails when `DIRECTORY/dev` is a directory. Before, it put the program inside under a hidden name and reported success.
- `README.md` names Clang 16 or later, which the build needs.
- `test_install.py` covers the first point.
