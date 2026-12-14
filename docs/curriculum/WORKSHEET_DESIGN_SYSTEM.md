# ClassDesk — Worksheet Design System

Version 1.0 proposal. Applies to educational printable materials, not the app UI DESIGN.md. Reference: approved Wolf layout and later explicit changes.

## 5. Illustration system

- EVERY core word in every level MUST have a clear, full, colorful illustration, including abstract words. Abstract meanings use a meaningful situation or object metaphor (e.g. partially filled glass, helpful gesture for goodwill); never leave the image blank.
- A/B: image above word on cards. C and D/E: all vocabulary images on the left, same bounding area and alignment. D/E: six words per page, consistent text columns and row height.
- Use the same source asset for the same sense across levels, study pages, speaking tasks and homework; distinguish genuinely different senses visually.
- Use one coherent art direction for the entire weekly pack: outline weight, color palette, proportions, shading, background and character design. Select characters only when they clarify meaning, and use object-only art where clearer; unit-specific character choices belong in the plan.
- MUST keep every illustration uncropped and undistorted. Preserve aspect ratio. Use contain-fit, not cover-fit; no stretching. Leave a visible white margin around the full subject, props, movement marks and labels. Grid extraction must follow actual artwork boundaries, not blindly divide a sheet if artwork crosses cells.
- No neighboring image fragments, clipped faces, limbs, food or objects, awkward scary poses, unintended visual noise or confusing duplicate scenes. Regenerate or manually re-extract bad assets rather than simply shrinking a cropped image.
- Use legible print-resolution source images. Aim for 300 effective ppi; flag lower-resolution assets for visual inspection, particularly enlarged cards. A low-res source cannot be made high-res merely by upscaling.
- MUST inspect each original asset and each placed illustration in the final PDF at actual intended print size (and zoomed-in for crop artifacts). Image-count checks alone do not establish visual quality.

## 6. Typography & page design

- Retain the approved monochrome worksheet layout with color illustrations. `CLASSWORK` is black; `HOMEWORK` label and homework title are red (reference #C22126). Creative/role-play materials and newspaper position blocks may use restrained color.
- Use a single approved font family/system with consistent weights and semantic sizes. Same semantic role within the same level/template = same font size, color and weight. Headings, instructions, Korean glosses, vocabulary words, question text and answer text can have distinct intentional styles; do not mix sizes randomly within a word bank, question list, card set or matching choices.
- Use a documented style-token table per template. Suggested starting values, subject to approved reference: title 24 pt, body/questions 14–15 pt, instructions 12–13 pt, footer 10 pt; A/B picture-card words approximately 24–26 pt. If the reference uses a different approved size, retain it consistently. Do not auto-shrink long vocabulary labels: wrap or redesign the layout.
- Word banks must use one font size, uniform spacing and a single clean background. If needed, use multiple lines with enough vertical padding. No pasted-looking white overlay, clipping, overflow or line collision.
- Keep large child-friendly writing areas. Match answer-line length to expected response; use wider columns and multi-line spaces when needed. Do not place the response line across the question text. Ensure a long word fits at realistic handwriting size.
- Keep headings and instructions connected to content. No unexplained empty areas, redundant labels, inconsistent margins, or awkward page breaks. Deliberate duplex blanks are exempt.
- Preserve standard approved Name/Date treatment unless explicitly asked to change it. No unrequested decorative redesign.


## 11. Duplex printing and cut-out pages

- Every cut-out sheet (stickers, speaking cards if retained, order/bill slips, activity pieces) MUST have a genuinely blank reverse when printed duplex. Insert a completely blank PDF page immediately after it; no footer, header, watermark or “BLANK PAGE” text on that reverse.
- A cut-out sheet must start on a recto (odd physical page within its print segment). If it would start on a verso, insert a blank before it or adjust the segment. The following blank verso must remain attached in the export.
- Apply parity per independently printed level or activity segment, not merely global page number. Recalculate print ranges after insertion. When a combined PDF is printed continuously, verify global parity too or provide explicit independent print ranges.
- Exception: two-sided functional items, such as a foldable menu, intentionally have content on both sides. Do not insert a blank between those sides. Separate orientation/duplex print jobs or give precise ranges and flip-edge instructions.
- Do not count blank pages as substantive classwork or homework. Blank pages must render visually white and have no visible text or artwork.


- Rendered proof is mandatory; use approved templates, preserve consistent font families/roles and actual child writing room. Original individual PNGs, stable asset IDs, white/transparent margins, no image-generated whole-page text.
