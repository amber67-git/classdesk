# ClassDesk — Worksheet Design System

Version 1.0 proposal. Applies to educational printable materials, not the app UI DESIGN.md. Reference: approved Wolf layout and later explicit changes.

## Where each rule is written

The design rules are written once, in [WORKSHEET_CORE_PRINCIPLES.md](WORKSHEET_CORE_PRINCIPLES.md). This file used to carry a second copy of three sections, and the copies had already begun to differ in wording. It now points to them instead.

| Topic | The one place it is written |
|---|---|
| Illustration system | [Core Principles §5](WORKSHEET_CORE_PRINCIPLES.md#5-illustration-system) |
| Artwork-first production gate | [Core Principles §5.1](WORKSHEET_CORE_PRINCIPLES.md#51-production-artwork-gate-owner-correction-2026-12-21) |
| Approved activity mockup fidelity | [Core Principles §6.1](WORKSHEET_CORE_PRINCIPLES.md#61-approved-mockup-to-printable-activity-edition-owner-correction-2026-12-21) |
| Typography & page design | [Core Principles §6](WORKSHEET_CORE_PRINCIPLES.md#6-typography--page-design) |
| Duplex printing and cut-out pages | [Core Principles §11](WORKSHEET_CORE_PRINCIPLES.md#11-duplex-printing-and-cut-out-pages) |
| Numbers, colours, label words, file-name pattern | [`curriculum/worksheet-rules.json`](../../curriculum/worksheet-rules.json) |

## Additions specific to the design system

- Rendered proof is mandatory; use approved templates, preserve consistent font families/roles and actual child writing room. Original individual PNGs, stable asset IDs, white/transparent margins, no image-generated whole-page text.

## Style tokens

Core Principles §6 asks for explicit tokens per template. Each pack records its table in the manifest (`styleTokens`: one entry per role with font, size and colour) and `worksheet-artifact-qa.py` compares every piece of text in the real PDF with it.

**Status of the values: PROPOSED, not measured.** The owner-approved Wolf reference PDF was not accessible to the review that wrote this section, so nothing below is a measurement. The sizes are the starting values Core Principles §6 already names; every other token is still open. They become the template only when the owner approves values measured from the reference.

The tokens will be measured from the approved Wolf PDF and then confirmed by the owner (education review 2026-12-15, forwarded by the owner; final approval pending). Until then `templateTokens.status` in `curriculum/worksheet-rules.json` stays `proposed`, the values below are not treated as measurements, and no run of the checker reports the template check (TPL-01) as passed: agreeing with an earlier pack is not agreeing with a template nobody has measured. When the measured table is approved, replace the table, set the status line here to MEASURED, set the status in the rules file to `measured` and record the measured roles there as `templateTokens.tokens` (role, font, size, color — the shape `--measure` prints), in one PR. From then on the checker compares every text role a pack declares with that list: a difference or a role the template does not have is flagged for a person, and only a run that made this comparison can show TPL-01 as passed.

| Token | Proposed value | Source |
|---|---|---|
| Title | 24 pt | §6 starting value |
| Body and question text | 14–15 pt | §6 starting value |
| Instructions | 12–13 pt | §6 starting value |
| Footer | 10 pt | §6 starting value |
| A/B picture-card word | 24–26 pt | §6 starting value |
| Font family and weights | to be measured | approved reference |
| Line height, paragraph spacing | to be measured | approved reference |
| Page margins | to be measured | approved reference |
| Question and card spacing | to be measured | approved reference |
| Free space above an answer line, A–F | A 19.0, B 15.9, C and D 12.7, E and F 9.5 mm | Core §4.3, proposed 2026-12-29 |
| Position of the weekly topic header and of the Name/Date line | to be measured | approved reference |

To measure a reference privately, run `python .github/scripts/worksheet-artifact-qa.py --measure REFERENCE.pdf`. It prints every font, size and colour the file uses with a sample of the text, the smallest margins, the most common distances between lines, the picture sizes, and where the header lines of the first page sit. Run it where the reference is; do not commit the reference or the output. Record the approved table here and nowhere else.
