# ClassDesk — Universal AI entry point

All providers and environments must use the owner-approved GitHub main revision, not stale chat history. Read relevant files at one exact commit SHA and record it. For curriculum and worksheet tasks read [Core Principles](docs/curriculum/WORKSHEET_CORE_PRINCIPLES.md), [Master Activity Library](docs/curriculum/MASTER_ACTIVITY_LIBRARY.md), [Book Report Library](docs/curriculum/BOOK_REPORT_ACTIVITY_LIBRARY.md), [Worksheet Design System](docs/curriculum/WORKSHEET_DESIGN_SYSTEM.md), [QA Checklist](docs/curriculum/WORKSHEET_QA_CHECKLIST.md), [Content Productization](docs/curriculum/CONTENT_PRODUCTIZATION.md), [AI Operating Model](docs/curriculum/AI_OPERATING_MODEL.md), and [Production Pipeline](docs/curriculum/PRODUCTION_PIPELINE.md). See [validation instructions](curriculum/README.md). For app work also read existing README.md and DESIGN.md. Do not change unrelated features or protected main directly. Keep private student data, credentials, source scans and CLAUDE.md out of Git. Permanent changes require owner-approved PR; update narrative rules and machine-readable rules/tests together. Before final release confirm latest governing revision, and block on failed or missing required checks. No claim of final readiness solely because PDF opens or CI passes.

## Execute explicit requests in the current turn (owner directive)

- Treat a clear request to create, revise, replace, export, validate or update an artifact or repository file, including a short approval that refers to a fully specified preceding task, as authorization to execute the requested scope immediately. Reuse the supplied requirements and latest accessible source files; do not ask the owner to repeat them or reconfirm an already authorized action.
- Start the necessary tool operations in the same turn. A plan, acknowledgement, progress message, proposed checklist or explanation alone does not satisfy an execution request. When work is feasible, perform the actual edits, export or commit, and verify the resulting artifact before the terminal response. Preserve unrelated content and approved design.
- Report completion only with evidence from the current operation: an existing downloadable output, confirmed commit or other verified result, together with actual checks performed and any remaining limitations. Never fabricate files, links, tool actions, checks, upload status or release approval.
- If a necessary source, permission, capability or decision is genuinely missing, finish independent safe portions first and state the exact blocker and minimum next input. Ask a focused question only when essential to proceed safely or accurately. Never imply that work will continue after the response or while the owner is away unless an authorized asynchronous mechanism has actually been started.
- This execution-first rule does not waive preflight, source fidelity, rights/privacy safeguards, visual and educational QA, approval requirements, protected-branch rules or the distinction between revised and verified artifacts. It applies to all ClassDesk-related file and repository work, not only weekly worksheets.

## Mandatory worksheet production preflight

Before generating artwork, authoring a page, or editing an existing pack, actually retrieve and read the current governing curriculum files and record the exact revision and relevant rule sections. Do not rely on memory, prior chat summaries, or a promise to check later. For a candidate pilot, use the pinned PR procedure below and disclose that basis. Open the approved visual references and confirm the current owner brief; record both in the private production evidence. Apply the artwork-first and mockup-fidelity gates in [Core §§5.1 and 6.1](docs/curriculum/WORKSHEET_CORE_PRINCIPLES.md). If required inputs or tools are unavailable, stop the affected build and state the blocker. An internal draft can explore content or layout, but an unfinished or visually nonconforming file must not be presented as a completed student-ready deliverable. Before handoff, independently review rendered pages and report actual evidence and uncompleted checks, not a generic completion checklist. When a pack has a production folder, `HANDOFF.md` in it says what is open and whose turn it is; a stage counts as passed only when `production-gate.py check` says so (Production Pipeline §2), never because a message or report does.

## Pin the revision before you start

Every provider does the same five steps; only the tool differs.

1. Find the commit `main` points to now.
   - git: `git fetch origin main && git rev-parse FETCH_HEAD`
   - GitHub API or connector: `GET /repos/amber67-git/classdesk/commits/main`, field `sha`
   - browser: https://github.com/amber67-git/classdesk/commits/main, "Copy full SHA" on the first commit
2. Read every file at that commit, not at "main": `git show <SHA>:<path>` or `https://raw.githubusercontent.com/amber67-git/classdesk/<SHA>/<path>`. Do not mix files from two commits, a branch, an open PR or an earlier chat.
3. Record the full 40-character SHA: in the manifest as `policyCommit`, and in the release report.
4. Before release, repeat step 1. If the SHA changed, compare the rules between the two commits (`git diff <old> <new> -- curriculum docs/curriculum AGENTS.md`, or `https://github.com/amber67-git/classdesk/compare/<old>...<new>`) and re-validate what the change affects. Record both SHAs.
5. In a checkout, `python3 .github/scripts/worksheet-qa.py --check-policy-commit <SHA>` confirms that the SHA is part of `origin/main` and that its rules are the ones being applied. A client that cannot run it states the SHA it read and says that this check was not run.

If `main` cannot be read, say so and do not call the work final.

A pilot test of a candidate branch before its merge is the one case that pins a commit that is not on `main`. It follows [the pilot procedure](docs/curriculum/PILOT_TEST_PROCEDURE.md), is labelled PILOT everywhere, and never makes a pack final.
