# Worksheet validation

Read AGENTS.md and the linked curriculum documents at the same approved main commit. The JSON registry holds the recovered detailed activities, the Worksheet(HM) families, the proposed ideas and the Book Report activity names; `python3 .github/scripts/worksheet-qa.py --inventory` prints the current number of each. It is not a complete recovery of the earlier Weekly Learning Pack v2.

## Where each rule is written

| What | The one place it is written | What keeps the other places in step |
|---|---|---|
| Teaching and design rules | `docs/curriculum/WORKSHEET_CORE_PRINCIPLES.md` | Other documents link to it; CI fails when a long line is repeated in two documents |
| Numbers, colours, label words, file-name pattern, required check IDs | `curriculum/worksheet-rules.json` | CI compares the numbers quoted in the documents with this file |
| Activity IDs, names, family mapping | `curriculum/activity-registry.json` | CI compares the lists and tables in the documents with this file |
| Result codes of the PDF check | `.github/scripts/worksheet-artifact-qa.py` | CI requires `WORKSHEET_QA_CHECKLIST.md` to explain exactly these codes |
| App behaviour and app UI | `README.md`, `DESIGN.md` | Not governed by this folder |

## The three checks

    python3 .github/scripts/worksheet-qa.py --self-test
    python3 .github/scripts/worksheet-qa.py manifest.json
    python  .github/scripts/worksheet-artifact-qa.py manifest.json --dir PACK_FOLDER --json report.json --approved-ref origin/main

1. `--self-test` checks the registry, the documents and synthetic manifests. Standard library only.
2. `worksheet-qa.py manifest.json` checks what a manifest *declares*. It opens no PDF.
3. `worksheet-artifact-qa.py` opens the real PDFs and illustration files and compares them with the manifest. It needs `PyMuPDF` and `Pillow` (versions pinned in `.github/workflows/worksheet-qa.yml`). `--approved-ref` also requires `policyCommit` to be part of that branch with the same rules and rule documents (`curriculum/`, `docs/curriculum/`, `AGENTS.md`) as the checkout. `--json` refuses a path that is the manifest, a file of the pack, or an existing file that is not a `.json` report.

Run check 3 privately. Real packs, source scans, answer data, manifests of real packs and the report file must not be committed: the repository is public. CI runs check 3 only on packs that `worksheet-fixtures.py` builds from generated shapes and placeholder text.

The result lines are FAIL, REVIEW and HUMAN; `docs/curriculum/WORKSHEET_QA_CHECKLIST.md` lists every code and what stays with a person. A run without FAIL is not release approval.

## Manifest

`policyVersion`, `policyCommit` (40-character SHA of the approved main commit whose rules were followed), `levels`, `files`, `printSegments`, `reviews`, and for check 3 `styleTokens`.

- `levels` (AB / C / DE): `coreWords` [{word, asset}], `vocabularyPages` [list of word arrays], `tasks` [{type, family, purpose, page}], `homework` [{page, purpose}], optional `extensionWords`.
- `files` [{name, sha256, pages}]. Exactly one name ends in `_Worksheet.pdf`.
- `printSegments` [{file, label, pages: [{kind}]}]. The segments of a file follow one another, so they give every physical page of the file in order. Each segment is printed on its own. Page kinds: normal, cutout, blank, menu-front, menu-back.
- `reviews` {checkId: {status, evidence}}. Reviews require evidence; conditional NEWS-01 / RP-01 / REG-01 may be NA with justification; the others require PASS.
- Page numbers are 1-based positions in the worksheet file (a task may name another file with `file`). A homework or task page must be a `normal` page of its file: blank backs and cut-out sheets never count. A homework page is listed once, and needs a task recorded for that page of the worksheet file.

Check 3 needs the manifest to say what each page is, so it can look for it in the file:

- on each page of `printSegments`: `level` (AB / C / DE), `purpose` (vocabulary, classwork, homework, activity, other), `title` (required on homework pages: the checker looks for this text in red), `orientation: "landscape"` where it applies. The vocabulary pages of a level, in order, are its `vocabularyPages`.
- `coreWords[].asset`: path of the illustration file, relative to the pack folder.
- `styleTokens` [{role, font, size, color}]: every font, size and colour the pack uses, as Core Principles §6 requires per template.
- on each task: `items` [{prompt, answer}] and, where the page has one, `wordBank`; `oneToOne: true` when each answer is used once; `answersAreCoreWords: true` when a task without a word bank must be answered with taught words; `openEnded: true` for speaking and free writing, which have no single answer.
- a page may carry `allow: ["CODE"]` with `allowReason` to record an owner-approved exception to one measured check on that page. The line is then reported as REVIEW with the reason.

## Activity IDs

IDs are permanent: add with the next free number, never renumber, reuse or delete. Withdraw with `"status": "retired"`; keep a corrected name's old form in `formerNames`. Tests check the shape of the registry (ID format, uniqueness across collections, valid family references), compare it with `main` (`--check-stability`), and compare it with the documents. No test fixes the number of entries, so a new type is one appended entry plus the matching line in the document.

Crosswalk: each detail/idea has a primaryFamily and optional alternativeFamilies. Set task.family to one of these based on the actual activity; for a family-only task, family equals type. Counting is by learning operation: a family-only label adds nothing when a selected detail already represents that family, and two detail IDs with the same name under the same family (the same operation filed under two skills) count once. Human review still checks whether distinct IDs actually represent distinct learning operations. The original HM classifications are preserved; the proposed mappings require educational review. Book Report IDs (`BR-…`) have no family mapping yet and are not accepted as weekly-pack task types.

## Differences from the ClassDesk app that the owner has not decided

These documents govern printable worksheets made outside the app; `README.md` and `DESIGN.md` govern the app. Nothing here changes the app. Three places where the two currently differ are recorded so that neither is changed by accident:

| Topic | App today (`index.html`, homework printouts) | These documents |
|---|---|---|
| Homework heading | Label in `#a71919`, title in black | Label and title in `#C22126` |
| Book Report printout | Two pages (fiction or nonfiction form) | One A4 page per book |
| Book Show & Tell printout | "Write five sentences. Practise sharing them aloud." with five lines | Five spoken prompts |

The app's weekly print pack (`ClassDesk weekly pack 1`) and this manifest are separate formats with separate purposes: the first lays out pages inside the app, the second is the release record of a pack produced outside it. Neither reads the other.

## CI

`.github/workflows/worksheet-qa.yml` runs the self-test, compares activity IDs with `main`, and runs the synthetic regression packs: three clean packs that must pass, and the same packs with one deliberate fault at a time, each of which must be reported under its expected code. Existing app CI (`validate.yml`) is separate and unchanged. Still to do with owner approval: run check 3 on the real packs in a private workspace, and decide whether these checks become required status checks.
