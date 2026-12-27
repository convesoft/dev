---
title: Build, test and publish dev for ARM64
status: done
type: feature
parent: dev-kxj5m7
blocked_by:
  - dev-vqw84p
created_at: 2026-12-27T10:35:37Z
closed_at: 2026-12-27T10:52:37Z
---

Goal: `dev` runs on Linux with an ARM64 processor, and every pull request proves it.

A trial build for aarch64-unknown-linux-musl with Blood 0.0.24 failed only at linking, because musl for ARM64 was missing.

- [x] Let `scripts/build.sh` build for the processor of the machine, for plain ARMv8-A there
- [x] Run the whole CI job on x86-64 and on ARM64. The ruleset of `main` requires a check named `ci`
- [x] Publish an ARM64 archive beside the x86-64 one, both in one SHA256SUMS
- [x] Pack LICENSE-APACHE and LICENSE-MIT into each archive
- [x] Let the install command of the README pick the archive by `uname -m`
- [x] Try the program on an ARM64 machine

## Proof

Pull request #33, CI run 52096271797 at 3dfc02a: 183 tests in the source, 0 without a pass, on x86-64 and on ARM64.

- The ARM64 program of that run is static. `llvm-objdump -d --mcpu=generic`, which knows only ARMv8.0, decodes all of its 230,737 instructions. The same check finds 594 newer ones in a build with Blood's default.
- Ruled out: `BLOOD_CPU=armv8-a`. In a cross build, Blood 0.0.25 ignores it, as it does any unknown name there, and compiles for ARMv8.2 with dotprod and LSE. Only `generic` works.
- The packing steps and the README command passed locally with made-up files and a fake `gh`. The release workflow has not run.

## Summary of Changes

CI builds and tests `dev` on x86-64 and ARM64, and the release packs both. The program for ARM64 is built for plain ARMv8-A with `BLOOD_CPU=generic`, because Blood ignores `armv8-a` without a message and then builds for ARMv8.2. Every instruction of the CI build decoded as ARMv8.0. CI does not repeat this check, so repeat it with a new Blood version.

Proof: the full suite passed on both platforms in CI. On an ARM64 machine, 153 of 154 program tests passed with the CI build, and the other one needs Blood, which that machine lacks.

The check `ci` needs a report of each platform, because GitHub can call a matrix a success although one job never got a runner.
