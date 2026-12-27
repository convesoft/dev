---
title: Build, test and publish dev for ARM64
status: todo
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-vqw84p
created_at: 2026-12-27T10:35:37Z
---

Goal: `dev` runs on Linux with an ARM64 processor, and every pull request proves it.

A trial build for aarch64-unknown-linux-musl with Blood 0.0.24 failed only at linking, because musl for ARM64 was missing.

- [ ] Let `scripts/build.sh` build for the processor of the machine, for plain ARMv8-A there
- [ ] Run the whole CI job on x86-64 and on ARM64. The ruleset of `main` requires a check named `ci`
- [ ] Publish an ARM64 archive beside the x86-64 one, both in one SHA256SUMS
- [ ] Pack LICENSE-APACHE and LICENSE-MIT into each archive
- [ ] Let the install command of the README pick the archive by `uname -m`
- [ ] Try the program on an ARM64 machine
