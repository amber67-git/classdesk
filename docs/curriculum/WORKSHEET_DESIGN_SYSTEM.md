# ClassDesk — Worksheet Design System

Version 1.0 proposal. Applies to educational printable materials, not the app UI DESIGN.md. Reference: approved Wolf layout and later explicit changes.

## Where each rule is written

The design rules are written once, in [WORKSHEET_CORE_PRINCIPLES.md](WORKSHEET_CORE_PRINCIPLES.md). This file used to carry a second copy of three sections, and the copies had already begun to differ in wording. It now points to them instead.

| Topic | The one place it is written |
|---|---|
| Illustration system | [Core Principles §5](WORKSHEET_CORE_PRINCIPLES.md#5-illustration-system) |
| Typography & page design | [Core Principles §6](WORKSHEET_CORE_PRINCIPLES.md#6-typography--page-design) |
| Duplex printing and cut-out pages | [Core Principles §11](WORKSHEET_CORE_PRINCIPLES.md#11-duplex-printing-and-cut-out-pages) |
| Numbers, colours, label words, file-name pattern | [`curriculum/worksheet-rules.json`](../../curriculum/worksheet-rules.json) |

## Additions specific to the design system

- Rendered proof is mandatory; use approved templates, preserve consistent font families/roles and actual child writing room. Original individual PNGs, stable asset IDs, white/transparent margins, no image-generated whole-page text.

## Style tokens

Core Principles §6 asks for a documented style-token table per template. Each pack records its table in the manifest (`styleTokens`: role, font, size, colour) and `worksheet-artifact-qa.py` compares every piece of text in the real PDF with it. No universal token table has been approved yet: the sizes in §6 are starting values "subject to approved reference". When the owner approves a table taken from the Wolf reference, record it here and nowhere else.
