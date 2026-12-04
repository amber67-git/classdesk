# Initial audit — 2026-12-03 KST

Scope: repository metadata/tree, README, DESIGN, CodeRabbit config, validation workflow, recent runs, branch ruleset and selected PR #74 code. Static inspection only: no browser execution, production data access, Firestore rules audit, full source review or independently executed tests.

## Baseline
- Main inspected at f64ed09de8b8909d5b369663b495e2794b720a62. Public repo, static Pages deployment; documented origin/storage/sync constraints.
- index.html about 1.81 MB. No build stage. Avoid unapproved architecture changes.
- Recent five workflow runs successful (four Validate, one Pages deployment). CI runs node .github/scripts/validate.mjs. This is not proof of functional correctness.
- Protect Main active: default branch, no bypass, PR required, zero approvals, required GitHub Actions check, deletion and force-push protection. https://github.com/amber67-git/classdesk/rules/28580699
- Claude Code and CodeRabbit observed on PRs. Automatic dispatch and staging not verified.

## PR #74: verified at head b2a0ad2b954223c61fb96ad54950b5b0b50eadef
Do not treat these as bugs in main until merged. Recheck latest revision before changes.

1. High — CSV identity: index.html lvmImport (around 9319) falls back to name even when a provided ID has no match. A stale ID can update another student. Only allow unique name lookup if ID absent; regression test archived ID/same-name cases.
2. High — Retest race: lvmSave (around 9268) records current test level on keep, not the result the teacher saw. Capture observed result at decision time; if it changes before save, retain review flag. Test sync between decision and save.
3. High — Overall reset: lvApplied prioritizes student.group; lvmSave writes test level into group, and lvReview suppresses review for finalized results. Separate test-following state from legacy group semantics or explicitly decide and document behavior; test finalized retest and existing group consumers. Do not clear groups indiscriminately.
4. Medium — Overall keep, unset story filter, CSV overlapping reads and pending count, keyboard focus and style consistency: review current code against CodeRabbit comments; verify each before fixing.
5. Documentation — lvSet is a future worksheet-selection helper, not evidence of integration with current print flow.

PR: https://github.com/amber67-git/classdesk/pull/74
Review: https://github.com/amber67-git/classdesk/pull/74#pullrequestreview-6153992686

## Outstanding safety and QA
Review Firestore rules and actual authorization boundaries using no live records; check repo/history for sensitive content privately. Confirm isolated staging and synthetic backup/restore tests. Expand feature tests. Owner approval policy is not technically enforced by current ruleset. No recommendation to change Pages origin or repository visibility before migration/hosting impact assessment.
