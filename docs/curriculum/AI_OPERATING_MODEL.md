# ClassDesk — AI Operating Model

Version 1.0 proposal. Vendor-neutral responsibility allocation, not a claim of configured automatic integration.

| Role | Default assignee | Responsibility | Accent |
|---|---|---|---|
| Owner & educational decision maker | Amber | Approve permanent changes, exceptions and release | #159447 |
| Curriculum & content director | ChatGPT Chat | Plan lessons, write worksheets, select source words, design illustrations, propose policy and activity updates | #006FE6 |
| Operations & QA | ChatGPT Work | Audit Drive materials, compare packs, independent PDF checks and QA report | #006FE6 |
| Independent reviewer | Claude Chat | Review teaching, ambiguity and contradictions; alternative proposals | #E85D04 |
| Repository maintainer | Claude Code | Manage tracked MD/JSON/tests, PRs, compatibility, CI | #E85D04 |
| Automated code review | CodeRabbit | PR code review; not educational or visual certification | #E5AD00 |
| Official version source | GitHub | Approved main, history, PR and CI evidence | #DC2626 |

Owner can delegate across providers; the role, not the brand, controls scope. White background, colored titles/borders, readable text; yellow text darken if necessary. These colors are for operational documents, not changes to existing app UI or student worksheets.

## Work protocol

1. At start fetch approved `main` and read AGENTS.md + linked docs at the same commit SHA. Chat/Work connector may require explicit retrieval; Claude Chat project may require sync; Claude Code fetch/pull and confirm ref. Do not assume cross-chat updates. If inaccessible, stop final release and disclose. Record policy version and exact SHA.
2. Plan weekly tasks with current rules, private source evidence and history; no unrelated change. Drafts can be produced offline but not certified.
3. Permanent rule changes: tracked issue/PR describing scope, old/new rules, relevant numeric checks, regression tests and migration. Weekly exception: owner approval + pack manifest; never silently overwrite global policy. Keep public repo free of private handover, student details, secrets and unauthorized content.
4. Maintainer makes branch, preserves existing app behavior and privacy safeguards, runs QA and requests review. CodeRabbit review where configured. Owner approves merge; do not merge automatically or push protected main.
5. Before release fetch main again; if governing files changed since the pinned SHA, compare and revalidate affected outputs (record old/new refs). No false claim that all services are synced. A PR is not the official version until merged.
6. Record final file hash, page ranges, reviewed counts, proof of automated checks plus human/AI visual/content evidence. Required FAIL or NOT CHECKED = NOT READY. No need to rerun unrelated app changes for every worksheet; retain exact reprint snapshots privately.

Production handoff: the author must complete the preflight and artwork-first sequence in AGENTS.md and Core §§5.1/6.1 before claiming that a printable pack has been built to specification. The independent reviewer checks the actual rendered export against the pinned visual references, not the author's description or the concept board. If the same provider performs both roles, record the separate review pass and do not imply independent external review occurred. A missing tool, rushed deadline, or context handoff never authorizes a lower-quality replacement; report the affected stage as incomplete. Keep both production and review evidence tied to the private artifact revision. For a rejected pack, record the cause, return to the failed stage and repeat the affected gates. [Production Pipeline](PRODUCTION_PIPELINE.md) is the machine-checked form of this handoff: the producer and the reviewer are different providers there, and each works only when the pack folder names it as next.

Existing README.md and DESIGN.md govern app behavior and UI; do not replace them. CLAUDE.md is private and must stay untracked per existing validation. Claude Code may use a local untracked pointer to AGENTS.md; other clients can use their own project instruction pointer. No duplicated full policy copies.
