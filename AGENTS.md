# ClassDesk — AI team instructions

Read README.md, DESIGN.md, .coderabbit.yaml and docs/WORKFLOW.md before work. Existing documented storage, payment, UI and deployment invariants take precedence over generic refactoring advice; surface conflicts rather than silently overriding them.

- Automatic by default, manual when needed. Reuse existing data and features; minimize repeated input and clicks.
- Preserve assessment results, teacher overrides, one-session overrides, print history and learning completion as distinct concepts. Never invent missing levels or records. Use stable student IDs.
- Existing static index.html PWA, Pages, localStorage and Firestore architecture stays in place unless a separate redesign is approved. Preserve origin, manifest identity, storage keys and sync timestamps.
- Never put real student data, backups, credentials, API keys, private screenshots or production tokens in this public repository, issues, PRs or fixtures. Use synthetic data and isolated test environments.
- Follow DESIGN.md, Korean/English UI and README Guide/version rules. Do not change runtime version just to propose team documentation.
- Separate branch and PR for changes. No direct main push, force push, automatic merge or production deployment without owner approval.
- Run node .github/scripts/validate.mjs and relevant feature tests; disclose unrun tests. Syntax validation is not functional QA.
- Verify CodeRabbit findings against current code; fix valid findings, justify rejection. Add regression cases for identity, imports, payments, sync, assessment and storage failures.
- Record scope, acceptance criteria, tests, risks and owner decisions in GitHub. Do not imply agent dispatch or tests happened without evidence.

See docs/PRODUCT.md, docs/ROADMAP.md and docs/AUDIT.md.
