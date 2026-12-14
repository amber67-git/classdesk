# ClassDesk — Worksheet QA Checklist

Version 1.0 proposal. Mandatory checks; machine gate is only structural evidence. Human/AI visual and content reviewers must record actual observations with the exact PDF hash. No private answer maps or student data in the public repo.

## 12. Mandatory QA release gate

Before calling any PDF “final”, complete ALL applicable checks. `FAIL` or `NOT CHECKED` on a mandatory check means `NOT READY`. Record evidence, not just a checkmark.

| ID | Check | Validation method |
|---|---|---|
| SRC-01 | Book vocabulary and questions verified against source | Human/content review + source manifest |
| VOC-01 | Exactly 6 / 10 / 12 distinct core targets; related words not counted twice | Automated manifest count + semantic review |
| VOC-02 | Every core word has a valid illustration; reuse by sense | Manifest + asset existence + rendered visual review |
| VOC-03 | Every exercise word bank and internal answer map match taught words/senses | Automated set/count checks + manual grammar/meaning check |
| LVL-01 | Difficulty visibly increases A/B → C → D/E | Curriculum review |
| HW-01 | ≥4 substantive homework pages per level; varied purposes | Automated page manifest count + human review |
| HW-02 | Red homework labels/titles, black classwork | PDF text-span/color checks |
| TYPO-01 | Semantic text sizes and fonts consistent; no overlap or overflow | Style token checks + extracted text bounds + rendered inspection |
| IMG-01 | All final illustrations complete, no neighboring fragments, no stretched aspect ratios | Asset geometry checks + full-size visual review of every placement |
| CUT-01 | Cut-out recto and blank verso; functional duplex menu intact | Automated page sequence, blank detection + print layout review |
| ACT-01 | No duplicated common activities; speaking cards justified | Content review |
| VAR-01 | Worksheet(HM) registry consulted; exercise codes mapped to all applicable areas and varied classwork/homework; speaking has genuine output | Plan/manifest, source example IDs, per-level diversity and repeat review |
| NEWS-01 | Opposing speakers grouped correctly; source and writing spaces present | Content + layout review |
| RP-01 | Integrated Order & Bill terminology and arithmetic consistent; sticker fit | Text/geometry checks + role-play walkthrough |
| PDF-01 | Files open, correct A4 sizes/orientations, render every page, no missing glyphs, clipped text or broken pages | Automated PDF parser/renderer + visual review |
| PDF-02 | Final names, page counts, print ranges and exact files match delivery | Automated filename and page manifest checks |
| REG-01 | Approved unchanged pages/assets have not unexpectedly changed | Render comparison / checksum where appropriate |

### Release report template

```
Pack ID:
Source/reference:
PDF files + SHA-256:
Page count + final print ranges:
Core word counts: AB / C / DE
Homework substantive page counts: AB / C / DE
Cut-out pages / blank backs / duplex menu pairs:
Exercise types by level (CLASSWORK / HOMEWORK A-codes and names):
Worksheet(HM) registry consulted / source example IDs:
Distinct task count, homework page purposes, speaking output and repeat justifications:
Automated checks: PASS / FAIL (attach log)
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
| VOC-01 | manifest word counts 6 / 10 / 12; `VOC-01/vocabulary-pages` `VOC-01/word-missing-on-page` | `VOC-01/word-on-other-page` | Words are distinct in meaning; near-synonyms not counted twice |
| VOC-02 | `VOC-02/asset-missing` `VOC-02/asset-broken` `VOC-02/asset-blank` `VOC-02/asset-reused` `VOC-02/asset-not-placed` `VOC-02/too-few-illustrations` | `VOC-02/asset-differs-across-levels` | The picture shows the taught sense and is clear at print size |
| VOC-03 | `VOC-03/answer-data-missing` `VOC-03/task-page-missing` `VOC-03/word-bank-duplicate` `VOC-03/word-bank-outside-taught-words` `VOC-03/word-bank-not-on-page` `VOC-03/prompt-not-on-page` `VOC-03/answer-not-in-word-bank` `VOC-03/answer-not-taught` `VOC-03/answer-shown-in-prompt` `VOC-03/answer-repeated` | — | One defensible answer; sense and part of speech match; no language or fact error |
| LVL-01 | — | `LVL-01/same-page-in-two-levels` | Difficulty rises A/B → C → D/E and suits the learner's age |
| HW-01 | manifest count of homework pages and purposes; `HW-01/duplicate-page` `HW-01/page-map-mismatch` | — | Each page is substantive, usable at home, not a copy of classwork |
| HW-02 | `HW-02/homework-label-missing` `HW-02/homework-label-color` `HW-02/homework-label-unexpected` `HW-02/homework-title-missing` `HW-02/homework-title-color` `HW-02/classwork-label-color` `HW-02/classwork-label-unexpected` | — | — |
| TYPO-01 | `TYPO-01/style-token` `TYPO-01/label-inconsistent` `TYPO-01/text-off-page` `TYPO-01/text-overlap` `TYPO-01/text-on-image` `TYPO-01/box-overflow` `TYPO-01/text-covered` | `TYPO-01/text-near-edge` `TYPO-01/mixed-sizes-in-line` | Writing room, answer-line length, page balance and page breaks |
| IMG-01 | `IMG-01/asset-edge` `IMG-01/aspect` `IMG-01/off-page` `IMG-01/clipped-or-covered` | `IMG-01/low-ppi` `IMG-01/rotated` `IMG-01/inline-image` | Neighbouring fragments, clipped faces or limbs, confusing scenes, one art direction |
| CUT-01 | manifest page order (cut-out on an odd page of its segment, blank back, menu pair); `CUT-01/blank-not-blank` | `CUT-01/global-parity` | A printed duplex proof |
| ACT-01 | — | — | No duplicated common activity; speaking cards justified |
| VAR-01 | manifest count of distinct exercise types; `VAR-01/homework-page-without-task` | `VAR-01/homework-repeats-classwork` | Different IDs really are different learning operations |
| NEWS-01 | — | — | Speakers under their real position; source attributed |
| RP-01 | — | — | Order and bill wording and arithmetic; sticker fit at 100% |
| PDF-01 | `PDF-01/open` `PDF-01/damaged` `PDF-01/page-size` `PDF-01/render` `PDF-01/empty-page` `PDF-01/missing-glyph` `PDF-01/font-not-embedded` `PDF-01/image-broken` | — | — |
| PDF-02 | manifest file-name pattern and page totals; `PDF-02/file-missing` `PDF-02/sha256` `PDF-02/page-count` `PDF-02/worksheet-file` `PDF-02/undeclared-file` | — | — |
| REG-01 | — | — | Approved pages and assets that should be unchanged are unchanged |

Limits of the measurements, stated so they are not over-read:

- A picture whose own file is already cropped is caught only when artwork reaches the edge of the image (`IMG-01/asset-edge`). A neighbouring fragment that floats inside the white margin is not measurable and stays with the reviewer.
- `IMG-01/clipped-or-covered` compares what the page shows with the embedded picture. It is not measured for rotated or inline pictures; those are flagged instead.
- A label is the word `HOMEWORK` or `CLASSWORK` at the start of its line, or alone at the end of the title line. The same word inside a sentence is ordinary text, also when it is bold: it neither satisfies nor breaks a label rule. A sentence that begins with the label word is read as a label.
- A page saved turned (a landscape page stored upright with a rotation) is measured in its stored space, so text and picture bounds are still checked; only the clipped-or-covered picture comparison is skipped there and flagged.
- Typography is compared with the style tokens the pack declares. Whether those tokens are the right ones for the approved reference is a human decision.
- Question and answer agreement is checked against the answer data in the manifest: membership, uniqueness, printed on the stated page, answer not shown. Whether the recorded answer is *correct* is not something a file can tell.
- A page-level exception (`allow` with `allowReason` in the manifest) turns one named FAIL on one page into a REVIEW line that quotes the reason. It is the record of an owner-approved weekly exception, not a way to silence a check.

## Implementation boundary

Automated rules verify manifest structure, core counts, per-level homework and task diversity, asset links and PDF-level checks where supplied. Semantic correctness, all crop fragments, visual balance, activity purpose and source fidelity require review. Required checks cannot be marked PASS without evidence. The public repository CI tests the validator with synthetic fixtures; private teaching packs must be validated separately in an authorized workspace. Do not treat a synthetic test PASS as a real pack release.
