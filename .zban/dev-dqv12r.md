---
title: Let two tests of parallel steps pass on machines with 16 KiB pages
status: todo
type: bug
priority: low
discovered_from: dev-wvcd08
created_at: 2027-01-02T16:53:56Z
---

On an Apple M1 with Linux (`getconf PAGESIZE` is 16384), `test_parallel.Parallel.test_signal_ends_dev_when_nobody_reads_why_a_server_cannot_start` and `test_signal_while_dev_announces_a_server` fail in every run: `dev` exits with 1 instead of 143. CI on ARM64 passes.

Probable cause, not proven: both tests ask for a pipe of 4096 bytes and fill it, but the kernel rounds the size up to one page, so the pipe never fills.

- [ ] Read the real size of the pipe back in both tests and fill that. Confirm on a machine with 16 KiB pages.
