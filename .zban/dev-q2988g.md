---
title: Guard hook fit() treats literal {args} in extension tasks as a placeholder
status: todo
type: bug
priority: low
discovered_from: dev-j866ph
created_at: 2026-12-28T02:39:03Z
---

In dev/hook.blood:140, fit() strips '{args}' tokens unconditionally. If an extension task is literally named '{args}' or declares args = ["{args}"] alongside [guard] refuse = ["dev-hello"], fit() drops '{args}' and can recommend dev pack for dev-hello pack even though dev pack runs dev-hello pack '{args}'.
