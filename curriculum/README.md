# Worksheet validation

Read AGENTS.md and the linked curriculum documents at the same approved main commit. The JSON registry holds the recovered detailed activities, the Worksheet(HM) families, the proposed ideas and the Book Report activity names; `python3 .github/scripts/worksheet-qa.py --inventory` prints the current number of each. It is not a complete recovery of the earlier Weekly Learning Pack v2.

## Where each rule is written

| What | The one place it is written | What keeps the other places in step |
|---|---|---|
| Teaching and design rules | `docs/curriculum/WORKSHEET_CORE_PRINCIPLES.md` | Other documents link to it; CI fails when a long line is repeated in two documents |
| Numbers, colours, label words, file-name pattern, required check IDs | `curriculum/worksheet-rules.json` | CI compares the numbers quoted in the documents with this file |
| Production gates: thresholds, roles, review questions, retry limits | `curriculum/production-rules.json` | `production-gate.py` reads it; `PRODUCTION_PIPELINE.md` explains it |
| Result codes of the production gates | `.github/scripts/production-gate.py` | CI requires `PRODUCTION_PIPELINE.md` to explain exactly these codes |
| Activity IDs, names, family mapping | `curriculum/activity-registry.json` | CI compares the lists and tables in the documents with this file |
| Result codes of the PDF check | `.github/scripts/worksheet-artifact-qa.py` | CI requires `WORKSHEET_QA_CHECKLIST.md` to explain exactly these codes |
| App behaviour and app UI | `README.md`, `DESIGN.md` | Not governed by this folder |

## Approved target vs current implementation

The owner approved the integrated English-first delivery target in [Core §2.1](../docs/curriculum/WORKSHEET_CORE_PRINCIPLES.md) and the separate [content productization policy](../docs/curriculum/CONTENT_PRODUCTIZATION.md). The rules file, both checkers and the synthetic fixtures now read two manifest contracts, chosen by `schemaVersion` and never converted into one another:

| | `schemaVersion` 1 (also when the field is absent): legacy split pack | `schemaVersion` 2: complete pack (Core §2.1) |
|---|---|---|
| Files | `_Worksheet.pdf`, optional role-play and teacher files | exactly one `YYYY_MM_Www_Topic_Complete_Pack_Status.pdf` |
| Name rule | `filenamePattern` | `completePack.filenamePattern`: numeric month, W01–W05, one lifecycle status |
| What a result means | the split files were checked; the report says it cannot certify a complete-pack export | the combined file was checked: teacher and student ranges, page map, bookmarks, answer isolation, lifecycle claim |

Status of the complete-pack contract: implemented and tested on synthetic packs only; it is a candidate until the owner approves this pull request. Open before it can support a release: a private pilot of a real complete pack, the measured style tokens (until then no pack can be named Verified), and the owner's decision on where the answer keys sit — after each level is the candidate default; a key that follows its level's student segment but not directly (for example all keys at the end) is reported as `PDF-02/answer-key-placement` for a person and not failed; a key placed before its student segment fails the manifest check. Do not treat split-file validation as verification of a combined export. Also open: how a separately delivered activity pack is recorded (Core §6.1, for example an activity edition with its own cover in an A/B and a C–D/E version). The complete-pack contract takes exactly one PDF per topic and the levels AB / C / DE, so such a pack cannot be given a manifest today; it is not measured and stays a person's review until the owner decides.

## The three checks

    python3 .github/scripts/worksheet-qa.py --self-test
    python3 .github/scripts/worksheet-qa.py manifest.json
    python  .github/scripts/worksheet-artifact-qa.py manifest.json --dir PACK_FOLDER --json report.json --approved-ref origin/main --previous EARLIER_1.json EARLIER_2.json
    python  .github/scripts/worksheet-artifact-qa.py manifest.json --dir PACK_FOLDER --json report.json --candidate-ref CANDIDATE_SHA
    python  .github/scripts/worksheet-artifact-qa.py --measure REFERENCE.pdf

1. `--self-test` checks the registry, the documents and synthetic manifests. Standard library only.
2. `worksheet-qa.py manifest.json` checks what a manifest *declares*. It opens no PDF.
3. `worksheet-artifact-qa.py` opens the real PDFs and illustration files and compares them with the manifest. It needs `PyMuPDF` and `Pillow` (versions pinned in `.github/workflows/worksheet-qa.yml`). `--approved-ref` takes the approved branch only, `origin/main` (`approvedRefs` in the rules file; any other branch or commit named there fails SRC-01), and requires `policyCommit` to be part of that branch with the same rules, rule documents (`curriculum/`, `docs/curriculum/`, `AGENTS.md`) and checkers (`worksheet-qa.py`, `worksheet-artifact-qa.py`, `production-gate.py`, `production-step.py`) as the checkout. `--candidate-ref` is for a pilot before a merge: it requires `policyCommit` to be part of the named candidate branch instead, marks the whole run as PILOT, and never counts as a check against the approved main (steps in `docs/curriculum/PILOT_TEST_PROCEDURE.md`). The two options exclude each other; the first line of every run, BASIS, says which applied. `--json` refuses a path that is the manifest, a file of the pack, or an existing file that is not a `.json` report; the report is written completely before it replaces an earlier one, and a run whose report could not be written says so and ends with exit code 2.

Run check 3 privately. Real packs, source scans, answer data, manifests of real packs and the report file must not be committed: the repository is public. CI runs check 3 only on packs that `worksheet-fixtures.py` builds from generated shapes and placeholder text.

`--previous` takes the manifests of the earlier packs (two to four) and flags a level that repeats the same exercise types or the same families, and a text role whose font, size or colour changed. `--measure` opens one PDF and prints what it finds: fonts, sizes and colours with a sample, the smallest margins, the usual distance between lines, picture sizes, and the header lines of the first page. Run it on the owner-approved reference to fill in the style tokens; its output quotes text from that file, so it stays private too.

The production and mockup-fidelity gates of Core §§5.1 and 6.1 are human evidence, recorded under the existing SRC-01, AST-01, VOC-02, IMG-01, TPL-01 and REG-01. Check 3 measures whether each picture is present, placed, sharp enough, in proportion and unclipped; it prints on every run that this says nothing about illustration quality or fidelity to the approved reference.

The result lines are FAIL, REVIEW, HUMAN and EVIDENCE; `docs/curriculum/WORKSHEET_QA_CHECKLIST.md` lists every code and what stays with a person. A run without FAIL is not release approval.

## Manifest

`policyVersion`, `policyCommit` (40-character SHA of the approved main commit whose rules were followed; in a pilot, of the candidate commit that was checked out), `topic`, `variety`, `levels`, `files`, `printSegments`, `reviews`, optional `extraAssets`, and for check 3 `styleTokens`.

- `topic`: the weekly topic exactly as the page header prints it.
- `variety` {previousPacks: [names of the two to four earlier packs that were compared], note, exceptions}: the names must differ, and with fewer than two, `note` says why (for example the first packs of a new student). `exceptions` [{level, rule: "families", reason}] records the teaching reason when a level uses fewer than four Worksheet(HM) families; it is printed beside the flag for a person to confirm. No other rule takes an exception here.

- `levels` (AB / C / DE): `coreWords` [{word, asset}], `vocabularyPages` [list of word arrays], `tasks` [{type, family, purpose, page}], `homework` [{page, purpose}], optional `extensionWords`.
- `files` [{name, sha256, pages}]. Split pack: exactly one name ends in `_Worksheet.pdf`. Complete pack: exactly one file.
- `printSegments` [{file, label, pages: [{kind}]}]. The segments of a file follow one another, so they give every physical page of the file in order. Each segment is printed on its own. Page kinds: normal, cutout, blank, menu-front, menu-back.
- `reviews` {checkId: {status, evidence}}. Status is PASS, FAIL, NOT CHECKED or NA. Reviews require evidence; conditional NEWS-01 / RP-01 / REG-01 / PARA-01 may be NA with justification (PARA-01 not when a paragraph-writing task is assigned); the others require PASS. An NA that is allowed and justified does not block the pack; FAIL, NOT CHECKED and an NA on any other check keep it NOT READY, and the files are still measured so the report is complete.
- Page numbers are 1-based positions in the worksheet file (a task may name another file with `file`). A homework or task page must be a `normal` page of its file: blank backs and cut-out sheets never count. A homework page is listed once, and needs a task recorded for that page of the worksheet file.

Check 3 needs the manifest to say what each page is, so it can look for it in the file:

- on each page of `printSegments`: `level` (AB / C / DE; a page shared by levels lists them in `levels` instead; every task and homework page needs one of the two), `purpose` (vocabulary, classwork, homework, activity, other), `title` (required on homework pages: the checker looks for this text in red), `orientation: "landscape"` where it applies, and `mode` (standard, activity, newspaper; standard when left out). The vocabulary pages of a level, in order, are its `vocabularyPages`.
- `coreWords[].asset`: path of the illustration file, relative to the pack folder.
- `styleTokens` [{role, font, size, color}]: every font, size and colour the pack uses, one entry per role, as Core Principles §6 requires per template.
- `extraAssets` [{id, asset, purpose, pages: [{file, page}]}]: every planned picture that is not a core-word illustration. `purpose` is one of the values in `worksheet-rules.json` (`assetPurposes`); `file` may be left out for the worksheet file.
- on each task: `items` [{prompt, answer}] and, where the page has one, `wordBank`; `oneToOne: true` when each answer is used once; `answersAreCoreWords: true` when a task without a word bank must be answered with taught words; `openEnded: true` for speaking and free writing, which have no single answer.
- a page may carry `allow: ["CODE"]` with `allowReason` to record an owner-approved exception to one measured check on that page. The line is then reported as REVIEW with the reason.

### Vocabulary plan (`vocabularyPlan`, Core §4.1)

An optional top-level block, read the same way in both schema versions; the core-word counts and everything else above are unchanged. It is the record a person reviews under VOC-01, VOC-03 and LVL-01. It holds source locations and review history, so it stays private with the manifest. A pack dated 2026-12 W04 or later (by the name of its worksheet file) owes it: without it the manifest check fails, and those three reviews are shown as NOT CHECKED whatever status the manifest records. An earlier pack may leave it out; nothing about its vocabulary calibration is then checked or certified.

- `version`, and `comparedPacks` [names of the two to four recent packs each level was compared with] or, with fewer than two, `baselineNote` saying why no comparable history exists.
- `levels.X.targets`: one entry for every core word of the level, and optionally one for a word in the level's `extensionWords`. Each target has `id` (a stable id for one lemma and sense, such as `gift.n.01`; the same id in another level or another pack stands for the same lemma, sense and part of speech), `word` (spelled as the core word), `lemma`, `sense`, `pos` (noun, verb, adjective, adverb, phrase, other), `instructionalRole` (core, topic, challenge — a different thing from the `coreWords` list, which names the study slots), `provenance` (book, topic, newspaper) with `sourceLocation` for a book word, `difficultyRationale`, `expectedOutcome` (recognition, comprehension, recall, guided-use, independent-use, transfer), `spellingRequired`, `assessmentEligible`, `status` (new, review, unknown — unknown when earlier exposure was not verified; it is never written as new to fill the field) and, for a review target only, `reviewHistory` [{pack, optional note}].
- optional `levels.X.mixReason` and `levels.X.sourceException`: the teaching reason for a mix other than the planning default, and the owner-approved exception when a study slot is filled from outside the book.

Failed: an incomplete record; a core word without exactly one target; an id or a lemma and sense used twice or with two meanings; a Challenge target that is assessment-eligible or spelling-required; `status` and `reviewHistory` that disagree. Flagged for a person, never failed: a mix of roles other than the planning default (AB 4 / 2 / 0, C 6 / 3 / 1, DE 7 / 3 / 2 for Core / Topic / Challenge), printed with its recorded reason; a study slot filled from outside the book (not raised for a STANDALONE complete pack); required spelling on a Topic target; and, with `--previous`, an id that stands for another lemma or sense in an earlier pack, and a target recorded as new that an earlier pack already has at the same level. The mix of each earlier pack is printed for the reviewer. No check judges whether a word is too hard, whether a role or a rationale is right, or whether the step from earlier packs is too large.

### Level schemes (`levelScheme`, Core §4.3)

A manifest that names no `levelScheme` is a legacy pack: levels AB, C and DE with 6 / 10 / 12 study words, at least four homework pages, and everything else in this file as written. Nothing recorded before the A–F scheme changes its meaning.

`"levelScheme": "af-v1"` selects the six-level scheme of `levelSchemes` in the rules file. It is a candidate, and only a complete pack (`schemaVersion: 2`) may use it:

| Level | Grade anchor | Study words | Planning mix (core / topic / challenge) | Activity band |
|---|---|---:|---|---|
| A | Pre-K | 4 | 3 / 1 / 0 | AB |
| B | Kindergarten | 6 | 4 / 2 / 0 | AB |
| C | Grade 1 | 8 | 6 / 2 / 0 | CD |
| D | Grade 2 | 10 | 7 / 2 / 1 | CD |
| E | Grade 3 | 10 | 7 / 2 / 1 | EF |
| F | Grade 4 | 12 | 8 / 2 / 2 | EF |

- `levels` has exactly the keys A to F. Each level has its own student segment of exactly 8 instructional pages, of which exactly 2 are homework with two different purposes. Blank backs are not counted; the teacher guide, the answer keys and the activity material are other segments.
- Levels E and F may have more than 8 pages when the teaching needs it (owner direction, 2026-12-30). The level then records `"pageExtension": {"reason": "…", "addedPages": [{"page": 41, "use": "reading"}]}`: one entry for each page above 8, with its page number in the file and its use (vocabulary, reading, reasoning or writing). Homework stays at 2 pages. Without that record, or on A to D, a ninth page fails.
- The study words stand on one or two vocabulary pages, each word once.
- Every activity segment names its band with `"band": "AB"` (or CD, EF), or `"bands": [...]` when bands share it. Material for all three bands is required. A band is not a level: an activity segment still has no `level`.
- The grade anchor describes the design target of the materials. It is not a field of a level, and it places no learner.
- Earlier packs given with `--previous` are compared only within one scheme. A legacy pack beside an A–F pack is reported as not comparable; no level letter is mapped to another.
- The study layout carries over from the legacy level each A–F level is compared with (Core §4.3; owner direction 2026-12-30): A as legacy A/B (picture above the word), D as legacy C (picture to the left), F as legacy D/E (picture to the left, two vocabulary pages of six words). These are measured.
- `activityTypes` lists the classwork and homework types of each level (Core §7.4; owner request 2026-12-30, the choice of types is `proposed`). It is a pool to rotate through: a plan that leaves it raises a question for the reviewer and does not fail. `sharedTypesAsk` is the number of shared types from which two levels of one pack are asked about. Legacy packs have no such list.
- B, C and E have no legacy counterpart. Where the picture stands and how many words a vocabulary page holds are not decided for them, so they are not measured; the report names them.

On every pack, legacy or A–F, a student, homework or activity page that prints an instructional role label (the phrases of `roleLabels`, such as “Challenge Words”) fails with `VOC-01/role-label-on-student-page`. Teacher pages may print them.

### Complete pack (`schemaVersion: 2`)

Everything above still applies to the student pages. A complete pack adds:

- `pack` {`id`, `edition` {`id`, `kind`: teaching / original / localized, `version`}, `dependency`: BOOK_DEPENDENT / BOOK_OPTIONAL / STANDALONE, `rights` {classroom, freePublic, commercial, digital: cleared / not-cleared / unknown}, `lifecycle` {`status`, `evidence`}, optional `distributionScope`}. The status in the file name must be `lifecycle.status`. Verified and Publication_Ready need the measured template and recorded evidence (`educationalReview`, `technicalCheck`, `artifactSha256` equal to the file's hash); Publication_Ready also needs `rightsClearance`, `distributionConditions` and cleared rights for its `distributionScope`. The file check adds that such a pack was run with `--approved-ref` and has no failure in the same run.
- on each print segment: `id` (stable), `section` (teacher-guide, student, answer-key, activity), `level` for a student or answer-key segment (`levels` when one answer-key segment serves several), `bookmark` (the PDF bookmark that opens its first page), `range` [first, last] in the final file, `orientation`, `duplex` (long-edge, short-edge, simplex). Order: the Teacher Guide first; the student segments in the order AB, C, DE; each level's answer key after its student segment; activity segments after the student segments. One orientation per segment. A segment that holds a menu (`menu-front`, `menu-back`) cannot be simplex. In an answer-key segment that several levels share, every key page names its `level` (or `levels`), so that each key is compared with the answers of its own level only.
- teacher pages carry `purpose: "teacher-guide"` or `"answer-key"` and may sit only in a segment of that section. They are never a task page, a homework page or a vocabulary page, and no student or activity segment may hold one. A blank back in a teacher segment either leaves `purpose` out or carries that same purpose; a blank page is never counted as a vocabulary page.
- stable IDs: `levels.X.moduleId`, `tasks[].id`, `coreWords[].assetId` (one per illustration file; two spellings of one path, such as `art/x.png` and `art/./x.png`, are one file).
- on each task: `languageTarget` and `cognitiveOperation` (both required, recorded apart), optional `prerequisites` [statements], `age` ("unknown" or {min, max, evidence}), `gradeSuitability` ("unknown" or [{jurisdiction, grades, evidence}]). A level or a task may not carry `grade`, `cefr`, `age` range without evidence or similar keys: a language level is not a school grade.
- optional `spreads` [{segment, left, right, purpose}]: pages that must lie open side by side; `left` is an even page counted inside its own segment.
- The Parent Note is never in the PDF. A legacy manifest that carries one of these fields is refused rather than read as a complete pack: `pack`, `spreads`, `section`, `bookmark`, `range`, `duplex`, `moduleId`, `languageTarget`, `cognitiveOperation`, `prerequisites`, `gradeSuitability`, `assetId`.

## Activity IDs

IDs are permanent: add with the next free number, never renumber, reuse or delete. Withdraw with `"status": "retired"`; keep a corrected name's old form in `formerNames`. Tests check the shape of the registry (ID format, uniqueness across collections, valid family references), compare it with `main` (`--check-stability`), and compare it with the documents. No test fixes the number of entries, so a new type is one appended entry plus the matching line in the document.

The registry keeps four kinds of activity apart: `detail` (the recovered catalog), `ideas` (proposals), `expansion` (activities the owner approved after the recovery, with the levels they are recommended for — advice, not a limit — and the date added; `paragraph: true` marks paragraph writing, `paragraphPrecursor: true` a step before it) and `bookReport`. A new owner-approved activity goes into `expansion` with the next free number of its skill prefix; `detail` only changes when more of the original catalog is recovered.

Crosswalk: each detail, idea or expansion entry has a primaryFamily and an alternativeFamilies list (write `[]` when there is none). Set task.family to one of these based on the actual activity; for a family-only task, family equals type. Counting is by learning operation: a family-only label adds nothing when a selected detail already represents that family, and two detail IDs with the same name under the same family (the same operation filed under two skills) count once. One activity counts as one exercise and as one family however many family tags its records carry, and a task or homework page must belong to the level that lists it. Human review still checks whether distinct IDs actually represent distinct learning operations. The original HM classifications are preserved; the proposed mappings require educational review. A level needs at least four distinct exercises (fewer fails). Four distinct declared families are recommended and six are the target: fewer than four is flagged with the reason recorded in `variety.exceptions`, four or five is flagged as below the target, and neither fails. Two IDs that carry one name under two skills keep their IDs; recorded under different families they are flagged for a person to confirm that the pack uses them as two activities. Book Report IDs (`BR-…`) carry a `proposedFamily` for the owner to review; until it is accepted they have no `primaryFamily` and are not accepted as weekly-pack task types.

## Differences from the ClassDesk app that the owner has not decided

These documents govern printable worksheets made outside the app; `README.md` and `DESIGN.md` govern the app. Nothing here changes the app. Three places where the two currently differ are recorded so that neither is changed by accident:

| Topic | App today (`index.html`, homework printouts) | These documents |
|---|---|---|
| Homework heading | Label in `#a71919`, title in black | Label and title in `#C22126` |
| Book Report printout | Two pages (fiction or nonfiction form) | One A4 page per book |
| Book Show & Tell printout | "Write five sentences. Practise sharing them aloud." with five lines | Five spoken prompts |

The app's weekly print pack (`ClassDesk weekly pack 1`) and this manifest are separate formats with separate purposes: the first lays out pages inside the app, the second is the release record of a pack produced outside it. Neither reads the other.

## Production gates

    python3 .github/scripts/production-gate.py init PACK_FOLDER --pack 2027_01_W01_Topic
    python3 .github/scripts/production-gate.py check PACK_FOLDER
    python3 .github/scripts/production-gate.py packet PACK_FOLDER --kind artwork
    python3 .github/scripts/production-gate.py bus EMPTY_FOLDER

These carry a pack from the request to the owner's approval, in order, and need `Pillow` and `pypdfium2`; the complete build also runs check 3, which needs `PyMuPDF`. [Production Pipeline](../docs/curriculum/PRODUCTION_PIPELINE.md) describes the gates, the files, the review packets and the private repository. Pack folders are private like everything check 3 reads.

## CI

`.github/workflows/worksheet-qa.yml` runs the self-test, compares activity IDs with `main`, and runs the synthetic regression packs: three clean packs that must pass, the same packs with Korean text in an embedded font that must pass too, and the same packs with one deliberate fault at a time, each of which must be reported under its expected code. The three units are also built as complete packs, clean and with the faults of that contract (file name, lifecycle claim, IDs, page map, bookmarks, teacher pages in student ranges, duplicated shared material). The vocabulary plan is tested on one unit: faulty records, a pack that owes a plan and has none, the flagged situations, and the comparison with earlier manifests. A third job takes a synthetic six-level pack through all production gates and through a simulated private repository, and repeats the known production failures one at a time; its pictures, words and reviewer are generated. Existing app CI (`validate.yml`) is separate and unchanged. Still to do with owner approval: the pilot of a real pack on this candidate branch (`docs/curriculum/PILOT_TEST_PROCEDURE.md`), measuring the style tokens from the approved Wolf reference, and deciding whether these checks become required status checks.
