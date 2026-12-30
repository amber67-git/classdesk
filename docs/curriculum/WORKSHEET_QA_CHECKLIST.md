# ClassDesk — Worksheet QA Checklist

Version 1.0 proposal. Mandatory checks; machine gate is only structural evidence. Human/AI visual and content reviewers must record actual observations with the exact PDF hash. No private answer maps or student data in the public repo.

## 12. Mandatory QA release gate

**Rights-first preflight (owner direction, 2026-12-30; human check):** Before content or artwork production, record the eligibility of each incorporated element for intended classroom, free-public and paid print/PDF distribution under [CONTENT_PRODUCTIZATION.md §1.1](CONTENT_PRODUCTIZATION.md#11-mandatory-rights-and-independence-preflight--before-production). Unknown or insufficient rights require exclusion and independent replacement before production, not deferred cleanup. At final review, compare the actual artifact with that inventory, record rights evidence and any excluded sources; do not mark rights clearance PASS without evidence. External read-aloud references are distinct from incorporated assets. This human gate does not create a new automated checker result code; the existing lifecycle/rights fields and final publication gate remain in force.

Before calling any PDF “final”, complete ALL applicable checks. `FAIL` or `NOT CHECKED` on a mandatory check means `NOT READY`. Record evidence, not just a checkmark.

| ID | Check | Validation method |
|---|---|---|
| SRC-01 | Book vocabulary and questions verified against source | Human/content review + source manifest |
| VOC-01 | Exactly 6 / 10 / 12 distinct core targets (level scheme `af-v1`: 4 / 6 / 8 / 10 / 10 / 12); synonyms grouped; accurate Synonym(s)/Antonym(s) labels and source relationships | Automated manifest count + semantic review (Core §4) |
| VOC-02 | Every core word has a meaning-specific illustration; no reuse across distinct tested senses | Manifest + asset existence + rendered visual review (Core §5) |
| VOC-03 | Word banks, questions, answers, scene/time references and English-first instructions (including any localized support) are accurate and unambiguous; grammar follows the verified weekly level target | Automated set/count checks + source, curriculum and child-facing prompt review (Core §4, §8) |
| LVL-01 | Difficulty visibly increases at every step, A → B → C → D → E → F (legacy packs: A/B → C → D/E); no level asks for more writing than Core §4.3 allows it, at most 2 words come from the level directly below, and definitions and sentences are not carried over unchanged | Production gate: shared words, repeated wording, planned writing + curriculum review |
| PARA-01 | When paragraph writing is assigned: organization fits the level (Core §7.3) | Writing review of the page and a sample answer; NA only when no paragraph task is assigned |
| HW-01 | Legacy AB/C/DE: ≥4 substantive normal written homework pages per level. `af-v1`: exactly 2 homework pages per level, with at least 2 purposes. Either scheme: varied purposes and visible, checkable responses; separately identified speaking assignment only as exception | Automated page manifest count + human output review (Core §8) |
| HW-02 | Red homework labels/titles, black classwork | PDF text-span/color checks |
| TYPO-01 | Semantic text sizes and fonts consistent; no overlap or overflow | Style token checks + extracted text bounds + rendered inspection |
| HWS-01 | Writing room fits answer length and realistic child handwriting at print size; for A–F the space above each line is at least the value in Core §4.3 (proposed) | Production gate: lines measured in the PDF + full-size visual review; record the print scale assumed |
| TPL-01 | Every text role keeps the template's size, spacing and position, week to week; nothing shrunk to fit | Text roles compared with the measured template in the rules file + change detection against earlier packs + visual review; cannot pass while the token table is only proposed |
| HDR-01 | Weekly topic header on every learning page, same style and place; Name and Date on one line at the upper right; a missing one blocks release | PDF text position checks; uncertain recognition is flagged and resolved before approval + visual review |
| IMG-01 | All final illustrations complete, undistorted, semantically aligned and visually consistent with the approved pack; replacements preserve art direction and layout | Asset geometry checks + full-size prompt/placement review + side-by-side reference and pack contact-sheet review (Core §5) |
| AST-01 | Illustration plan made before layout and complete; extra assets declared with stable IDs and placed where planned | Manifest asset plan + file and placement checks + coverage review |
| MODE-01 | Standard learning pages black-and-white apart from pictures and homework red; full colour only on activity material; on a newspaper page the only colour is the pale position blocks, and on a newspaper homework page also the red HOMEWORK label and title | PDF colour checks on standard pages + a person reviews every learning page declared `activity` or `newspaper` |
| CUT-01 | Cut-out recto and blank verso; functional duplex menu intact | Automated page sequence, blank detection + print layout review |
| ACT-01 | No duplicated common activities; speaking cards justified | Content review |
| VAR-01 | Variety at both levels: at least four detailed exercise types (required); four Worksheet(HM) families recommended, six the target; earlier packs compared; speaking has genuine output | Manifest counts per level, recorded reason when below four families, comparison with the earlier packs' manifests, repeat review |
| NEWS-01 | Opposing speakers grouped correctly; source and writing spaces present | Content + layout review |
| RP-01 | Integrated Order & Bill terminology and arithmetic consistent; sticker fit | Text/geometry checks + role-play walkthrough |
| PDF-01 | Files open, correct A4 sizes/orientations, render every page, no missing glyphs, clipped text or broken pages | Automated PDF parser/renderer + visual review |
| PDF-02 | Final names, page counts, print ranges and exact files match delivery; declared facing-page pairs are visible together in the actual print segment | Automated filename and page manifest checks + manual two-page book-view review (Core §11.1) |
| REG-01 | Approved unchanged pages/assets have not unexpectedly changed | Render comparison / checksum where appropriate |

### Release report template

```
Pack ID:
Basis: approved main <SHA> / PILOT on candidate branch <name> <SHA> (not a release) / not verified
Source/reference:
PDF files + SHA-256:
Page count + final print ranges:
Facing-page plan: segment, local and final PDF left/right page numbers, linked content, purpose, exceptions, evidence of book-view or physical print proof:
Core word counts: AB / C / DE
Homework substantive page counts: AB / C / DE
Cut-out pages / blank backs / duplex menu pairs:
Exercise types by level (CLASSWORK / HOMEWORK A-codes and names):
Worksheet(HM) registry consulted / source example IDs:
Distinct task count, homework page purposes, speaking output and repeat justifications:
Earlier packs compared (names) and what repeats on purpose:
Automated checks: PASS / FAIL (attach log)
Evidence per check — automated: PASS / FAIL / FLAGGED / NOT CHECKED · person: PASS / FAIL / NOT CHECKED / NA
  Template consistency (TPL-01, HDR-01):
  Book-source footer (HDR-01, SRC-01): correct verified title, presence and consistent placement on all applicable pages; blank backs and functional exceptions respected.
  Handwriting space (HWS-01), print scale assumed:
  Paragraph structure (PARA-01), when assigned:
  Variety, family level and detailed level (VAR-01):
  Source scene/time, lexical relationships and weekly grammar alignment (VOC-01, VOC-03):
  Checkable written homework, instruction clarity (HW-01, VOC-03):
  Prompt-image semantic alignment and any regenerated assets (VOC-02, IMG-01):
  Asset coverage (AST-01):
  No crop or distortion (IMG-01):
  Replacement illustration consistency (IMG-01): approved reference IDs/version, replacement IDs/version, side-by-side evidence, affected page/level placements, result:
  Design mode (MODE-01):
  Facing-page learning flow and binding clearance (PDF-02, TPL-01, HWS-01, CUT-01):
Style tokens: measured from (reference file) / proposed, not measured
Rendered pages reviewed: n / total
Illustration placements reviewed: n / total
Content review: PASS / FAIL / NOT CHECKED
Exceptions approved by user:
Open issues:
Release status: READY / NOT READY
```

- PDF parsing/rendering success is not the same as content verification or visual QA. Thumbnail contact sheets alone are not sufficient to certify artwork crops or handwriting space. Do not claim physical print testing if only screen rendering was done.
- Fix failures, regenerate, and rerun the checks on the exact final artifact. No silent exceptions. Do not deliver a failed draft under the `final` label.


## What a file measurement can and cannot settle

`worksheet-artifact-qa.py` opens the real PDFs and illustration files and prints three kinds of line. **FAIL**: a measured fact breaks a written rule, so the pack is NOT READY. **REVIEW**: the measurement is only a warning sign, and a person has to look at the named page. **HUMAN**: questions no measurement answers; they are printed on every run so that a run without FAIL is never read as approval.

| ID | FAIL (measured) | REVIEW (flagged for a person) | HUMAN (always a person) |
|---|---|---|---|
| SRC-01 | `SRC-01/policy-commit` | — | Every book word and question is in the real book text |
| VOC-01 | manifest word counts 6 / 10 / 12 (level scheme `af-v1`: 4 / 6 / 8 / 10 / 10 / 12); `VOC-01/vocabulary-pages` `VOC-01/word-missing-on-page` `VOC-01/study-layout` `VOC-01/role-label-on-student-page`; a recorded vocabulary plan that is incomplete or contradicts itself, or is missing in a pack that owes one (manifest check) | `VOC-01/word-on-other-page` `VOC-01/mix-differs-from-planning-default` `VOC-01/study-slot-not-from-book` `VOC-01/target-id-means-something-else` `VOC-01/recorded-new-but-in-earlier-pack` | Words are distinct in meaning; near-synonyms not counted twice |
| VOC-02 | `VOC-02/asset-missing` `VOC-02/asset-broken` `VOC-02/asset-blank` `VOC-02/asset-reused` `VOC-02/asset-not-placed` `VOC-02/too-few-illustrations` | `VOC-02/asset-differs-across-levels` | The picture shows the taught sense and is clear at print size |
| VOC-03 | `VOC-03/answer-data-missing` `VOC-03/task-page-missing` `VOC-03/word-bank-duplicate` `VOC-03/word-bank-outside-taught-words` `VOC-03/word-bank-not-on-page` `VOC-03/prompt-not-on-page` `VOC-03/answer-not-in-word-bank` `VOC-03/answer-not-taught` `VOC-03/answer-shown-in-prompt` `VOC-03/answer-repeated` `VOC-03/teacher-content-on-student-page` | `VOC-03/answer-not-on-answer-key` `VOC-03/topic-spelling-required` | One defensible answer; sense and part of speech match; no language or fact error |
| LVL-01 | — | `LVL-01/same-page-in-two-levels` | Difficulty rises at every step (A to F, or A/B → C → D/E in a legacy pack) and suits the learner's age |
| PARA-01 | manifest: review cannot be NA when a paragraph task is assigned | — | Organization fits the level and the kind of writing |
| HW-01 | manifest count of homework pages and purposes (legacy: at least 4 pages; `af-v1`: exactly 2 of the instructional student pages); `HW-01/duplicate-page` `HW-01/page-map-mismatch` | — | Each page is substantive, usable at home, not a copy of classwork |
| HW-02 | `HW-02/homework-label-missing` `HW-02/homework-label-color` `HW-02/homework-label-unexpected` `HW-02/homework-title-missing` `HW-02/homework-title-color` `HW-02/classwork-label-color` `HW-02/classwork-label-unexpected` | — | — |
| TYPO-01 | `TYPO-01/style-token` `TYPO-01/label-inconsistent` `TYPO-01/text-off-page` `TYPO-01/text-overlap` `TYPO-01/text-on-image` `TYPO-01/box-overflow` `TYPO-01/text-covered` | `TYPO-01/text-near-edge` `TYPO-01/mixed-sizes-in-line` | Page balance and page breaks; nothing squeezed to fit |
| HWS-01 | — | — | Writing room for the expected answer and a child's handwriting |
| TPL-01 | — | `TPL-01/token-changed` `TPL-01/token-differs-from-template` `TPL-01/role-not-in-template` `TPL-01/template-role-not-declared` | Sizes, spacing and positions are those of the approved template |
| HDR-01 | `HDR-01/topic-missing` `HDR-01/topic-inconsistent` `HDR-01/name-date-missing` `HDR-01/name-date-line` | `HDR-01/topic-uncertain` `HDR-01/name-date-uncertain` `HDR-01/header-not-readable` `HDR-01/topic-not-on-activity-page` `HDR-01/page-purpose-not-stated` | Header is small and unobtrusive |
| IMG-01 | `IMG-01/asset-edge` `IMG-01/aspect` `IMG-01/off-page` `IMG-01/clipped-or-covered` | `IMG-01/low-ppi` `IMG-01/rotated` `IMG-01/inline-image` | Neighbouring fragments, clipped faces or limbs, confusing scenes, one art direction |
| AST-01 | `AST-01/asset-missing` `AST-01/asset-broken` `AST-01/asset-blank` `AST-01/asset-not-placed` | `AST-01/undeclared-picture` `AST-01/picture-not-identified` | The plan covers what the pack teaches; nothing decorative or unsuitable |
| MODE-01 | `MODE-01/color-on-standard-page` | `MODE-01/non-standard-mode-on-learning-page` | Colour serves the activity |
| CUT-01 | manifest page order (cut-out on an odd page of its segment, blank back, menu pair); `CUT-01/blank-not-blank` | `CUT-01/global-parity` | A printed duplex proof |
| ACT-01 | `ACT-01/shared-page-duplicated` | — | No duplicated common activity; speaking cards justified |
| VAR-01 | manifest count of distinct exercise types; `VAR-01/homework-page-without-task` | `VAR-01/homework-repeats-classwork` `VAR-01/below-family-recommendation` `VAR-01/below-family-target` `VAR-01/repeats-previous-pack` `VAR-01/previous-pack-not-comparable` `VAR-01/same-name-two-skills` | Different IDs really are different learning operations |
| NEWS-01 | — | — | Speakers under their real position; source attributed |
| RP-01 | — | — | Order and bill wording and arithmetic; sticker fit at 100% |
| PDF-01 | `PDF-01/open` `PDF-01/damaged` `PDF-01/page-size` `PDF-01/render` `PDF-01/empty-page` `PDF-01/missing-glyph` `PDF-01/font-not-embedded` `PDF-01/image-broken` | — | — |
| PDF-02 | manifest file-name pattern and page totals; `PDF-02/file-missing` `PDF-02/sha256` `PDF-02/page-count` `PDF-02/worksheet-file` `PDF-02/undeclared-file` `PDF-02/bookmark-missing` `PDF-02/bookmark-stale` `PDF-02/parent-note-in-pdf` `PDF-02/lifecycle-status-not-supported` | `PDF-02/answer-key-placement` `PDF-02/teacher-page-not-marked` `PDF-02/print-table-range-not-found` | Complete pack: guide and answers right and sufficient; print table, bookmarks and ranges tried on the final file |
| REG-01 | — | — | Approved pages and assets that should be unchanged are unchanged |

Limits of the measurements, stated so they are not over-read:

- A picture whose own file is already cropped is caught only when artwork reaches the edge of the image (`IMG-01/asset-edge`). A neighbouring fragment that floats inside the white margin is not measurable and stays with the reviewer.
- `IMG-01/clipped-or-covered` compares what the page shows with the embedded picture. It is not measured for rotated or inline pictures; those are flagged instead. An inline picture cannot be compared with the illustration plan either, so it is also flagged as `AST-01/picture-not-identified` and the asset check is not shown as passed.
- A label is the word `HOMEWORK` or `CLASSWORK` at the start of its line, or alone at the end of the title line. The same word inside a sentence is ordinary text, also when it is bold: it neither satisfies nor breaks a label rule. A sentence that begins with the label word is read as a label.
- A page saved turned (stored a quarter turn round and marked to be shown upright) is judged as the reader sees it: header, Name and Date line, study layout and margins are measured in the displayed page. Only the clipped-or-covered picture comparison is skipped there and flagged.
- Typography is compared with the style tokens the pack declares. Whether those tokens are the right ones for the approved reference is a human decision. `--measure REFERENCE.pdf` reads the fonts, sizes, colours, margins and line distances out of a reference file, so the tokens can be measured; until that has been done on the owner-approved reference they are proposed values.
- The topic header is the smallest line in the top band of the page that contains the manifest's `topic`. Its font, size and starting point are compared across pages of the same paper format; its colour is not. A page whose purpose is `activity` or `other`, or is left out, may go without the header in its top band; that is flagged for a person, also when the topic stands somewhere in the body. An ordinary page with purpose `other` or none is not measured as a learning page at all (header place, Name and Date), and is flagged so that a person states its purpose or confirms it. Name and Date are recognized as the field words followed by a colon, by typed underscores, or by a drawn writing line that starts just after the word.
- On a learning page (vocabulary, classwork, homework) a missing topic header or a missing Name or Date field is a FAIL. "Missing" means the page has readable text and shows no trace of it. When recognition is uncertain the line is a REVIEW instead, and it has to be resolved — the file corrected, or a person's decision recorded — before final approval: `HDR-01/topic-uncertain` (the header band carries part of the topic, or the topic runs over two lines), `HDR-01/name-date-uncertain` (the bare words stand in the header band without anything that marks them as fields, or the fields are printed lower on the page), `HDR-01/header-not-readable` (the page has no readable text at all, outlined or scanned; or its body can be read but the header band holds a picture or filled shapes where the topic or the fields were not found, which may be the header saved as outlines). Blank backs, cut-out sheets and menu panels are not learning pages and are not measured for this.
- Families per level: fewer than four is `VAR-01/below-family-recommendation`, with the teaching reason from the manifest (`variety.exceptions`) beside it or a note that none is recorded; four or five is `VAR-01/below-family-target`. Neither fails the pack. Fewer than four distinct exercise types (every level scheme), or fewer homework purposes than the scheme requires (legacy AB/C/DE: four; `af-v1`: two), fails in the manifest check and has no exception.
- Vocabulary plan (Core §4.1, manifest field `vocabularyPlan`): the checkers read the record, not the words. They fail a plan that is incomplete or contradicts itself (a core word without a target, an id used for two senses, a Challenge target marked for assessment or required spelling, a review target without its history) and a pack dated from December week 4 of 2026 that has none; in both cases VOC-01, VOC-03 and LVL-01 are printed as NOT CHECKED for the person's column, whatever the manifest claims. Four situations are flagged and never failed: `VOC-01/mix-differs-from-planning-default` (the mix is a planning default; the recorded reason is printed beside it), `VOC-01/study-slot-not-from-book` (with the recorded owner exception, not raised for a standalone complete pack), `VOC-03/topic-spelling-required`, and, when earlier manifests are given, `VOC-01/target-id-means-something-else` and `VOC-01/recorded-new-but-in-earlier-pack`. The mix of every compared pack is printed for the LVL-01 reviewer. No line says that a word is too hard or too easy, that a role or a rationale is right, or that the step from earlier packs is acceptable.
- Artwork and mockup fidelity (Core §§5.1, 6.1): the picture checks measure presence, placement, resolution, proportion and clipping. Every run prints that an automated PASS under IMG-01, AST-01 or VOC-02 is not a statement about illustration quality or fidelity to the approved reference. A separately delivered activity pack has no manifest contract yet (one PDF per topic, levels A/B, C and D/E), so it is not measured at all and stays a person's review until the owner decides how it is recorded.
- `VAR-01/same-name-two-skills`: two IDs with one name stay two IDs. Recorded under one family they count once; recorded under different families they count twice and a person confirms that they are two activities in this pack. When counting them as one would take the level below the minimum of exercise types, the line says so.
- The study layout check finds each core word nearest to its own picture and compares the two positions, and compares picture sizes on the page. It does not judge card borders, spacing or how the page looks.
- The colour check runs on standard pages only. A learning page declared `activity` or `newspaper` is not measured for colour: it is flagged, and a person confirms that the colour belongs there (on a newspaper page, only the pale position blocks; a newspaper homework page keeps the red HOMEWORK label and title, which `HW-02` measures in every mode). The check reads the colour of text, lines and shapes. Pictures are never measured for colour, so a picture that is itself a coloured page design is not caught.
- Complete pack, teacher pages: page size, file integrity and style tokens are measured. The topic header, the Name and Date line and the colour mode are rules of student pages and are not applied to them. Whether the answers and teaching notes are correct is not measured.
- Complete pack, answer isolation: `VOC-03/teacher-content-on-student-page` is raised when a page of a student or activity range prints one of the teacher labels (Answer Key, Teaching Notes, Teacher Guide) or is identical to a teacher page. Answers written into a student page without such a label are not detectable; that stays with the reviewer. `VOC-03/answer-not-on-answer-key` compares the recorded answers with the text of the level's key and is only a flag, because a key may print an answer in another form. Each key is read for its own level: in a segment that several levels share, the manifest must name the level of every key page.
- Complete pack, bookmarks and print table: a bookmark must carry the segment's name and open its first page. The Teacher Guide is searched for each final range written as `9-14` or `9 to 14`; a table worded otherwise is flagged (`PDF-02/print-table-range-not-found`), not failed, and a single-page range is only a weak match.
- `ACT-01/shared-page-duplicated` finds an identical activity or cut-out page in two print segments of a complete pack. The same activity re-typeset differently is not found, so the automated column of ACT-01 never shows PASS.
- `PDF-02/lifecycle-status-not-supported`: a complete pack named Verified or Publication_Ready fails when anything else failed in the run, a page could not be measured, or the run was not checked against the approved branch. In a complete pack the cut-out parity flag of the whole file (`CUT-01/global-parity`) is not raised: the file is never one duplex job, and the manifest requires the cut-out on an odd page of its own segment.
- A picture is "undeclared" when it matches no illustration file the manifest names. Decorative lines and shapes drawn by the layout are not pictures and are not listed.
- Comparison with earlier packs happens only when their manifests are passed with `--previous`; otherwise the run says that it was not compared, and the manifest's own list of earlier packs is a declaration. A file passed there that records no exercises, none for one of the levels, or exercises without their family, is flagged as not comparable for that part. The run prints which manifests it compared beside the names the manifest gives; whether they are the same packs is for a person to confirm.
- An EVIDENCE line shows `automated` and `person` side by side for each check. `automated: PASS` covers the measured part of that check only, and appears only when those measurements ran on every page: if one page cannot be read, or a content page is empty, no page-level check shows PASS. `NOT CHECKED` there means nothing was measured for it in this run: TPL-01 is measured only against the measured template (`templateTokens.tokens` in the rules file, present once `templateTokens.status` is `measured`), so it is never shown as PASS while the token table is proposed, and a role that only the template or only the pack has is flagged, not passed; agreeing with a `--previous` manifest detects a change and proves nothing about the template; SRC-01 only with `--approved-ref`, never in a pilot. A person's PASS never turns a measured FAIL into a pass, and the other way round.
- The first line of a run, BASIS, says whose rules were applied. `--approved-ref origin/main`: the approved main, the only basis for a release; the option accepts no other branch or commit (naming one fails SRC-01, and a Verified pack measured that way fails `PDF-02/lifecycle-status-not-supported`). Either way the rule files and the two checkers of the checkout are compared with the manifest's `policyCommit`; an edited checker is reported like an edited rule file. `--candidate-ref BRANCH_OR_SHA`: a pilot on a candidate branch before its merge; every such run is marked PILOT, its last line starts with `PILOT ON CANDIDATE RULES`, SRC-01 stays NOT CHECKED, and its result is not a release decision. Neither: not verified. [PILOT_TEST_PROCEDURE.md](PILOT_TEST_PROCEDURE.md) gives the steps.
- Question and answer agreement is checked against the answer data in the manifest: membership, uniqueness, printed on the stated page, answer not shown. Whether the recorded answer is *correct* is not something a file can tell.
- A page-level exception (`allow` with `allowReason` in the manifest) turns one named FAIL on one page into a REVIEW line that quotes the reason. It is the record of an owner-approved weekly exception, not a way to silence a check.

## Restaurant pilot feedback: required semantic review

In addition to the measured results above, the reviewer must explicitly assess the requirements in Core Principles §§4, 5 and 8 on the exact rendered pack. Record page/item, learning objective, expected response, issue and resolution privately. Check the illustration together with the printed prompt (agent/recipient, action, setting, source phase, intended behavior and possible competing interpretations); check synonym/antonym labels and core-concept deduplication; compare grammar exercises against the verified weekly level curriculum; verify simple English instructions and any localized directions request the same specific response and all ordinary homework leaves a visible answer. If a semantic check fails, correct the task or regenerate the image, preserve the layout, update the asset and answer data, rerender and re-review affected pages. Mark the corresponding existing review ID FAIL or NOT CHECKED until resolved. Geometry, word-bank membership or a declared manifest label alone cannot establish these outcomes. These are strengthened human-review requirements using the existing IDs, not claims that new automatic semantic checks have been implemented.

## Replacement illustration consistency review (Core §5)

Use the approved pack artwork as a direct visual reference. Inspect the replacement alongside the original reference set at comparable scale and on every affected rendered page. Compare character identity/proportions, outline, palette/saturation, shading, background, composition, whitespace, visual size and alignment. Record the contact-sheet comparison and placement evidence in the private QA report; FAIL for a mismatch, NOT CHECKED for missing reference/evidence. A semantically correct but stylistically inconsistent illustration must be corrected before release. Retain the existing IMG-01 and VOC-02 review IDs; no automated style-similarity measurement is implied. A geometry PASS is not a visual consistency PASS.

## Facing-page review (Core §11.1)

Review every independently printed segment using its actual orientation, binding and flip settings. For the standard portrait duplex left-bound segment, open the rendered first page alone, then inspect local even/next-odd pairs together. Confirm all planned simultaneous-reference pairs really face each other, the learning sequence is coherent, and inner margins leave the content and handwriting spaces accessible after binding. Do not treat a required blank back, a legitimate standalone task, or a functional two-sided prop as a failed preferred spread. Verify page numbers, all manifest mappings and cutout parity again after reordering. Record exceptions and whether the evidence is a rendered book view or an actual print proof. An unresolved declared facing-page dependency is a PDF-02 failure; layout or handwriting defects remain under TPL-01/HWS-01 and blank/cutout defects under CUT-01. This is a mandatory manual review under existing check IDs; the current automated checker does not validate facing-page dependencies or physical binding clearance.

## Book-source footer review (Core §6)

Under HDR-01 and SRC-01, manually check the exact book title, unobtrusive footer placement, readability and preservation of writing space on every applicable rendered learning page. Check that newspaper attribution remains intact and blank backs remain blank. Missing or incorrect required source footers must be resolved before release. The current checker does not automatically verify book-source footers; do not report that measurement as implemented.

## Complete-pack transition review (Core §2.1)

For the owner-approved delivery target, inspect the exact integrated artifact: guide and accurate print table, PDF bookmarks, level-specific student segments, common activities, teacher-only answer section, English-first accessibility, source footer and absence of Parent Notes. Confirm that the page references, task and asset locations, section boundaries, hashes and local duplex/facing-page parity describe the actual exported file. Review standalone claims and external rights under [CONTENT_PRODUCTIZATION.md](CONTENT_PRODUCTIZATION.md). Record separate evidence for the teaching and derived distribution editions. For a manifest with `schemaVersion` 2 the checkers measure part of this on the combined file: the file name and its lifecycle status, the hash and page count, the page map of every print segment, the bookmarks, teacher pages kept out of student ranges and counts, and identical pages that should exist once. The check IDs and thresholds are the ones above; nothing was relaxed for student pages. What stays with a person: whether the guide and the answers are right and sufficient, English-first accessibility, the source footer, standalone claims and rights. A result on split files (`schemaVersion` 1) says in its own lines that it cannot certify a complete-pack export; do not use it to label the integrated PDF Verified.

## Cross-week vocabulary difficulty review (Core §4.1)

Record the reviewer, exact pack hash, vocabulary-plan version and comparison packs. Use existing mandatory VOC-01, VOC-03 and LVL-01 rather than introducing unimplemented machine IDs. The record itself is the manifest field `vocabularyPlan` described in [curriculum/README.md](../../curriculum/README.md): the checkers test that it is complete and consistent and print each level's mix beside the earlier packs, under these same IDs, and settle none of the judgements listed here.

- VOC-01: confirm each target's source, distinct intended sense and instructional role; compare the planned mix with the actual study pages. Confirm any deviation from planning defaults has a pedagogical rationale and any source exception is explicitly approved.
- LVL-01: compare each tier with its recent comparable packs, record language and conceptual difficulty separately, and check that the expected output and optional stretch work suit the tier. Document a missing historical baseline rather than inventing one. Record examples of any difficulty jump and how the materials address it.
- VOC-03: check target-by-target expected outcomes, spelling/recall requirements, assessment eligibility, and consistency across study pages, tasks, answer keys, guides and illustrations. Check all affected occurrences after replacements, including partial spelling prompts. Confirm optional stretch vocabulary is not silently made compulsory.
- Record evidence of planned review opportunities and distinguish previously taught words from new ones. The private vocabulary plan can supply this evidence without exposing book scans, student data or answer maps.

- VOC-01 / VOC-03 student-facing review (Core §4.2): inspect every rendered student vocabulary, classwork, homework and activity page. Instructional roles Core / Topic / Challenge must remain teacher-only/private; no role-specific headings, labels, badges, color blocks or "Optional challenge" vocabulary prompts. Retain accurate linguistic labels (POS, Synonym(s), Antonym(s)). Confirm optional stretch targets are not required for spelling, recall or assessment even without a visible label. Record any failure and correct affected pages before release. Printed role wording is measured: a student, homework or activity page that prints a phrase of `roleLabels` in the rules file fails. Headings by colour, badges, grouping and position cannot be measured and remain a human review.
- LVL-01 / VOC-01 cumulative review: compare recent comparable packs and the private Master Vocabulary Bank for level fit, sense identity and history. Do not impose a fixed new/review percentage or penalize a weekly list of entirely new suitable targets. Document intentional reuse of a study slot, avoid mislabeling previously taught words as new, and distinguish missing history from known history. Verify that the scheduled two-month review/test samples actually taught, eligible targets, with a review opportunity beforehand; exclude optional stretch and unassigned spelling. Assessment implementation and individual records remain private and separate.
- Level schemes: a manifest names its scheme in `levelScheme`; without one it is a legacy AB/C/DE pack under the legacy thresholds. Under the candidate scheme `af-v1` the checkers require the A–F totals (4/6/8/10/10/12), exactly 8 instructional student pages per level (E and F: more only with a recorded `pageExtension`) with exactly 2 homework pages (blank backs, teacher pages, keys and activity material not counted), activity material for each band AB, CD and EF, and a complete pack. A target whose earlier exposure was not verified is recorded as `unknown`. Levels are never translated between schemes: an earlier pack of another scheme is named as not comparable. The study layout is measured for A, D and F, which take it from the legacy level they are compared with (A/B, C, D/E; F also two vocabulary pages of six words). Not measured for A–F and left to a person: the study layout and the words per vocabulary page of B, C and E, the revised source-slot rules, and everything about the private Master Vocabulary Bank, which lives in the ClassDesk app and not in this repository. Never use a legacy PASS to certify an A–F pack, and never read an `af-v1` PASS as a release.

A structural count or synthetic CI success alone cannot establish these judgments. Until the vocabulary plan and actual pages are reviewed, the applicable human checks remain NOT CHECKED.

## Run as the child of each level (Core §4.4)

Do every student page once as the child that its level is meant for, on the rendered page and before the answer key is opened. In the production pipeline the record is the `child` entry of each page card; in a pack that is checked by hand, write one line for each page: what the child thinks the page wants, what the child does, where the child is likely to go wrong, and the result.

- VOC-03: the child understands the instruction, the example and what each number, box and line is for. A page the child misreads is FAIL, also when its key is right.
- LVL-01: the page is harder than its counterpart one level down and easier than the one a level up, reading texts included, and does not look like either.
- HWS-01: the child's answer, in a child's handwriting, fits the space.
- Write in the evidence that this was a prediction by an AI. Do not record it as a classroom trial. Observations of real children are recorded separately, without names or student work, and outrank it.

## Production and mockup-fidelity review (Core §§5.1, 6.1)

Apply the existing SRC-01, AST-01, VOC-02, IMG-01, TPL-01 and REG-01 review gates; this table adds human evidence requirements, not result codes of the two worksheet checkers. The gates that enforce its order, and their own codes, are in [Production Pipeline](PRODUCTION_PIPELINE.md).

| Stage | Required private evidence | Failure action |
|---|---|---|
| Policy preflight | Actual files read at a pinned revision; latest owner decisions; source and visual references opened | Stop production when required policy/reference access is missing; record NOT CHECKED |
| Artwork before layout | Complete asset inventory and individually inspected final art, side-by-side quality and meaning review against references | Regenerate or correct artwork; do not deliver placeholders or unapproved icon substitution |
| Real-size design proof | Rendered A4 cover/representative page against the approved mockup and a page-level plan; art direction, text, margins and response space checked | Revise the proof before expanding to other pages |
| Final visual review | Actual PDF renders of all pages and variants, references alongside them, exact version/hash, asset placement and semantic review; comparison of unchanged content | FAIL on material visual mismatch or wrong meaning; NOT CHECKED when evidence is absent |
| Handoff | Named checks, specific observations, corrected findings and unresolved issues tied to the exact delivered files | Do not present a known nonconforming draft as completed or student-ready |

For visual review distinguish the readability of text, the quality of illustration itself, fidelity to the approved style, and semantic appropriateness. Inspect each, not merely the number of assets, font/glyph rendering, blank pages or bounds. Compare all activity versions and the main worksheet against their own respective references. The Christmas mockup is an activity-edition reference, not a reason to change the standard worksheet style. Store rejected examples and evidence privately; use the last approved reference for the next iteration rather than treating the rejected version as a new baseline.

## Implementation boundary

Automated rules verify manifest structure, core counts, per-level homework and exercise-type diversity, the number of families against the recommendation, the asset plan, the header, the study layout, the page colour mode and PDF-level checks where supplied. Semantic correctness, all crop fragments, visual balance, activity purpose and source fidelity require review. Required checks cannot be marked PASS without evidence. The public repository CI tests the validator with synthetic fixtures; private teaching packs must be validated separately in an authorized workspace. Do not treat a synthetic test PASS as a real pack release. The order of production, the independence of the review and the owner's approval are checked by the production gates, not by these two checkers.
