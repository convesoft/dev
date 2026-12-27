---
title: Let the tests of steps pass with one CPU
status: todo
type: task
priority: low
discovered_from: dev-az0j4k
created_at: 2026-12-27T21:56:12Z
---

Goal: the tests pass in a container with one CPU.

Some tests in `dev/tests/test_parallel.py` wait until two `light` steps run, but one call runs only as many of them as there are CPU threads.

Reproduction: `DEV=PATH dev exec taskset -c 0 python3 dev/tests/run.py test_light_steps_run_together_and_needs_order_them` ends after 15 seconds with a failure. With `-c 0,1` it passes.

- [ ] Find every such test with `taskset -c 0`
- [ ] Use a `shared` step beside a `light` one where the test is not about `light` steps
- [ ] Decide what the others do with one CPU. A skipped test counts as a failure here
