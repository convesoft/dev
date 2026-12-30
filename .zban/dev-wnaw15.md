---
title: Update Mara to 0.4.1-rc.6 and Blood grammar to 0.0.28
status: in-progress
type: task
created_at: 2026-12-30T23:52:33Z
---

Update `dev` from Mara `0.4.1-rc.4` to `0.4.1-rc.6` and update the pinned Blood grammar in `.mara/config.toml` from `0.0.24` to `0.0.28`.

- [x] Update pinned `@convesoft/mara` version in `.github/tools/package.json` and `.github/tools/package-lock.json` and `AGENTS.md` to `0.4.1-rc.6`
- [x] Run `mara code update blood` to update `.mara/config.toml` to Blood `0.0.28` and confirm `dev setup` caches cleanly
- [x] Run `mara project validate`, `dev checks`, and Mara revision comparison against `main`
- [ ] Open PR, pass independent review and CI on both architectures, and squash-merge
