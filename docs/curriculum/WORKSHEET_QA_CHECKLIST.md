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


## Implementation boundary

Automated rules verify manifest structure, core counts, per-level homework and task diversity, asset links and PDF-level checks where supplied. Semantic correctness, all crop fragments, visual balance, activity purpose and source fidelity require review. Required checks cannot be marked PASS without evidence. The public repository CI tests the validator with synthetic fixtures; private teaching packs must be validated separately in an authorized workspace. Do not treat a synthetic test PASS as a real pack release.
