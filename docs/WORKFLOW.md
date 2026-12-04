# Development workflow

Owner: product decisions, actual usability and explicit release approval.
ChatGPT: product/architecture design, technical audit, acceptance criteria and handoff when invoked.
Claude Code: implementation and verified review fixes.
CodeRabbit: PR review. GitHub Actions: repeatable validation.
GitHub: shared task/code/review record. Connection alone does not imply automated dispatch.

Backlog → Ready → In progress → Review → QA → Owner approval → Merged.

1. Record scope, expected behavior, acceptance criteria, dependencies and exclusions.
2. Inspect existing code/docs; create a separate branch. Keep unrelated changes out.
3. Run validation and feature tests; open PR with evidence, risks, migration and rollback implications.
4. Verify latest commit review findings; fix valid issues and rerun tests. Escalate unresolved high-risk findings.
5. Use isolated synthetic-data testing; do not assume staging exists. Record mobile/desktop checks where applicable.
6. Owner explicitly approves release; only then merge. Main deploys via Pages. No auto-merge.
7. Verify deployed version and smoke checks; record outcome. Propose reversible fixes rather than erasing live data.

## Enforcement versus policy
Protect Main enforces PRs, the existing Actions check, and deletion/force-push restrictions. Required approval count is zero; CodeRabbit thread resolution is not enforced. Owner approval and review resolution are team policy, not technical guarantees. Green CI alone does not authorize release.

## PR checklist
- [ ] Acceptance criteria and scope satisfied
- [ ] Stable IDs, storage/sync, money and privacy invariants preserved
- [ ] Validation and feature/regression evidence
- [ ] Review findings addressed or justified
- [ ] Applicable Guide/version/docs updated
- [ ] Explicit owner release approval

Automatic Claude dispatch, additional reviewers and staging require separate confirmed setup. Avoid unbounded repair loops.
