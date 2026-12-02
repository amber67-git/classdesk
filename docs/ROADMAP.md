# Development priorities

Status snapshot; Issues/PRs track live state.

## P0 — safety
- [x] Protect Main ruleset verified.
- [ ] Check public repository and history for private data/secrets without reproducing them; inspect Firebase security separately.
- [ ] Isolated staging and synthetic backup/restore test; preserve production origin.
- [ ] Verify feature coverage; add regression tests for payments, schedules, sync, imports and assessment.

## P1 — delivery
- [ ] Resolve verified level-manager risks in PR #74; owner review.
- [ ] Personalized worksheet MVP: approved pack/manifest import, validation, per-skill selection, dependencies, page budget, preview and one-click PDF output.
- [ ] Test mixed levels, missing inputs, incompatible pages, retests, temporary/persistent overrides and failed imports.

## P2 — operations
- [ ] Batch printing, optional name/date, independent print/completion history.
- [ ] Workflow audit across curriculum, schedules, lesson records, payments, reports.
- [ ] Use Issues/PRs for handoff; evaluate bounded agent dispatch.

## P3 — future
- [ ] Multi-tenant architecture, access isolation and migration assessment.
- [ ] Consider modularization only after coverage and explicit design decision; no rewrite by default.
