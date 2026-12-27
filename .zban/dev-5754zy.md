---
title: Pack a library at the top of its repository
status: in-progress
type: feature
parent: dev-a5z5we
discovered_from: dev-7jxs8q
created_at: 2026-12-27T18:09:05Z
---

`dev npm pack` refuses `from = "."`, so a library whose `package.json` is beside `dev.toml` cannot be packed. That is the usual place in a repository with one library.

- [ ] `from = "."` packs what npm would pack from the folder of `dev.toml`
- [ ] The tarballs and the temporary folder of `pack` never get into the package, also with DIRECTORY inside the repository
- [ ] REQ-NPM-PACK, REQ-NPM-SETTINGS and `npm/dev-npm.md` say so
