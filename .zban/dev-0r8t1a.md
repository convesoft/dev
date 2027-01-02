---
title: Name the GCC runtime in descriptions of programs that are not static
status: todo
type: task
priority: low
discovered_from: dev-rf9n9q
created_at: 2027-01-02T15:07:01Z
---

A static musl build names the runtime files of GCC or Clang since #135. A usual dynamic build also contains small parts of them and of glibc (`crt1.o`, `crtbeginS.o`, `libgcc.a`), which REQ-BLOOD-INPUTS does not track. An update of GCC or glibc alone keeps the old pass.

- [ ] Describe these files for every build target. A cross target without them must keep its description or decline on purpose.
