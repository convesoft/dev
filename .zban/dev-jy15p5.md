---
title: Remove the scratch folder when scripts/build.sh gets SIGTERM
status: todo
type: bug
priority: low
discovered_from: dev-rf9n9q
created_at: 2027-01-02T15:07:01Z
---

Found in the review of #135, and older than it. `scripts/build.sh` removes `dist/.dev.XXXXXXXX` in a trap on EXIT, which Bash does not run on SIGTERM. `scripts/pack-release.sh` handles it.

- [ ] Remove the folder on HUP, INT and TERM too, and end with the status of the signal.
- [ ] Cover it in `test_blood_reuse`.
