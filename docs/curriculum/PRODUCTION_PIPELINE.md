# ClassDesk — Production pipeline

Version 1 proposal. It turns the production rules that were written for people and AIs to follow into gates that a program checks. Core Principles, the Design System and the QA Checklist still say what a good pack is; this document says how a pack moves from request to release, what stops it, and who acts next. The numbers are in `curriculum/production-rules.json`, the program is `.github/scripts/production-gate.py`.

## 1. Three promises, and how they are kept

| Promise | How |
|---|---|
| A stage does not pass because somebody says so | Every run measures the files again from the first gate on and stops at the first gate that does not pass. `state.json` is an output; a claim in it is never read as a result. |
| Nobody carries files or instructions between the AIs | A pack is a pull request in a private repository. After each push the workflow writes `HANDOFF.md`, prepares the next review and labels the pull request with who is next. The label starts the agent. |
| A review is evidence, not a report | The reviewer answers from pictures of the real artwork and the real PDF pages. The sheet counts only if the pictures were opened, the deliberately wrong ones among them were caught, and GitHub shows that the reviewer's app, not the producer's, signed it. |

## 2. The gates

| Gate | Passes when |
|---|---|
| G0 Policy and production preflight | The rule files were read at the pinned commit (their hashes match). The request is recorded as the owner's own request to make something. The approved reference pictures are opened files. Producer and reviewer are the two different providers that `production-rules.json` names; a pack cannot choose its own. Every field has the type it should have. No owner decision or blocker is open. |
| G1 Sources and commercial rights | Everything that enters the pack is cleared for commercial use with evidence. Books and references are named and not reproduced. Nothing is derived from an uncleared work. |
| G2 Educational and content design | Word counts, planning mix, page counts and homework pages fit the level scheme. Levels A to C have worked examples. No page asks for more writing than its level can do, and no word returns at the next level with the same wording. Every word has its source. Then the independent design review passes. |
| G3 Illustrations | Every word and page has its finished picture, listed before layout. Size, margins, leftovers, primitive shapes and repeated drawings are measured. No proof or build exists yet. Then the picture-by-picture review and the contact sheet pass. |
| G4 A4 proof | Representative pages of every level are A4, with embedded fonts and the approved pictures whole and undistorted. Then the page review passes, with each page done as the child of its level (Core §4.4). |
| G5 Complete build | The same for every page, the guide, activities and keys included. A printed example is no answer to an exercise on its page; on another page of its level it becomes a question for the final review. So do lines with too little room to write, study sentences that come back as exercises, study pages that two levels share, and a sentence asked of Level A. Then the manifest, the plan and the repository's own PDF checker (`worksheet-artifact-qa.py`), run now and not read from a report. |
| G6 Independent review of the final PDF | Every page that is not blank, the run as the child of each level on every student page (Core §4.4), the answers, the guide, pages that are the same at two levels, and each point that the PDF checker leaves to a person. After a correction, no page outside its scope has changed. |
| G7 Owner decision | The rules themselves are approved: a pack made under a `candidate` commit ends as `PILOT DONE, RULES NOT APPROVED`. The owner typed `APPROVE <pack> r<revision> <first 8 characters of the PDF's SHA-256>` on GitHub, and nobody edited that comment. |

A change to a file sends the pack back to the gate that owns the file. Reviews are tied to what they looked at: a new picture reopens the review of that picture and of the pages that show it, a new definition reopens the questions of its level. Everything else stays approved. Only the questions about answers, usability, the guide and rights are asked again for every new PDF.

A pack has all levels of its scheme when it reaches G5. `partialScope` in `job.json`, with the owner's words, lets a smaller set of levels be worked on up to G4. These gates cover the A–F scheme; a legacy AB / C / DE pack keeps the checks it was made for.

## 3. The files of a pack

`job.json` is the production state that people and AIs write. `state.json`, `issues.json`, `HANDOFF.md` and `REPORT.md` are what the program makes of it. A new conversation, or another provider, needs only this folder and the pinned rules to go on.

| File | Holds |
|---|---|
| `job.json` | `packId`, `revision`, `levelScheme`, `levels`; `policy` (commit, basis, ref, hashes of the files that were read); `request` (intent, quote, source); `roles`; `references`; `decisions` (approved ones quote the owner, proposed ones are never applied); `ownerQuestions`; `blockers`; `revisions` (reason, pages, issues) |
| `sources.json` | One row per source: origin, use, commercialUse, license, evidence, access, reproduced, derivedFrom; excluded ones with what replaced them |
| `plan/vocabulary.json` | Per level: word, role, sense, pos, definition, example (the sentence on the study page), source, location, asset |
| `plan/pages.json` | Per page: id, level, kind, title, workedExample, sentenceStarter, writing and writingLines (what a child writes there and on how many lines), activity (the type from Core §7.4, on every reading, classwork and homework page; a missing one, one outside the level's list, one used for both classwork and homework, or two levels with largely the same types is a question for the reviewer), illustrations or noPictureReason; extensionUse for an added E or F page, with the reason under `extensions` |
| `art/inventory.json` | Per picture: id, meaning, depicts, source, file, shape (`scene` for a full background), status |
| `proof/proof.json`, `build/build.json` | The PDF, and `pageOf`: the PDF page of each planned page. The build also names its manifest (curriculum/README.md) |
| `review/<packet>/` | The cards, the packet, the answer sheet |
| `issues.json` | One record per defect: id, code, severity, revision, place, expected, observed, responsible, failed corrections, status, retest |
| `state.json` | Result of every gate, open problems, changed files, gates checked again, next actor, hash of every input file |

JSON files in a Git repository were chosen over a database or a shared document: every version stays readable, both AIs can already write to GitHub, and a program can compare them.

## 4. Pictures

1. Open the approved references and record them in `job.json`.
2. List every picture the words and pages need before any page is laid out: an id, one meaning, and what must be visible.
3. Make each picture as its own finished file. A mock-up or a sheet of drawings is not a set of pictures.
4. The program measures size, blank files, drawings that run into the edge, leftovers of a neighbour, flat shapes, and one drawing used for two meanings. A clean border around a cut drawing does not hide the cut: the picture inside the border is measured. Where the background was cleaned after the cut, the program can only point at a side that ends in a straight line; the card then asks the reviewer about that side.
5. The reviewer opens every picture on its card and compares the whole set with the references on the contact sheet.
6. Pages are built from the approved files. The program then finds each picture on the printed page and compares it with its file: missing, replaced, covered, stretched or coarse pictures stop the pack.

What the measurement cannot say: whether a drawing is beautiful, whether it means what it should, and whether a character looks the same on every page. That is the reviewer's part, and a PASS of the measurement never replaces it. If a picture cannot be made, its status is `blocked`; nothing simpler takes its place.

## 5. Rights before production

`sources.json` is filled in before the plan. Content and fonts need `commercialUse: cleared`, the license, and where it was read. Anything `unknown` or `incompatible` is marked `excluded` and replaced by original work; that is routine and needs no question to the owner. A book can be a `reading-resource` with `reproduced: false`. G6 asks the reviewer about the inventory again, on the final file. The gates record and compare what was declared. They cannot judge whether a declaration is true in law.

## 6. How a review works

1. The workflow makes a packet: a card for each picture or page that has no valid review, one or two cards that are wrong on purpose, and for artwork the contact sheet. Every card shows a random code. The packet stores the codes only as sealed hashes. In the private repository the seal also needs a key that only the workflow has, so the packet does not give away which cards are the planted ones, and only the workflow can say whether a sheet counts.
2. The reviewer opens the pictures and fills in `answers.json`: the code, the item, a verdict for every check, what was seen, and quotes for the questions about text. On a card of a student page the reviewer also does the page as the child of that level and fills in `child`: `first`, `does`, `trouble` and `result` (`alone`, `helped` with `help`, or `stuck`). A page passes only with this record, and never with `stuck`. A changed page is run again; an unchanged one keeps its record.
3. `production-gate.py submit` checks that the sheet is complete, says nothing about the codes or the planted errors, and prints a signing line. The reviewer's app posts it on the pull request.
4. The sheet does not count when a code is wrong, a planted error was passed, an observation is empty or repeated, a quote is not in the material, a card or packet was changed, or the signature is missing or comes from another app.

The run as a child is a prediction by the reviewing AI. The program checks that it was written for each page, not that it is right, and no real child took part. `REPORT.md` says so and lists the pages where the run expects a child to need help. Activity pages, which several levels share, are looked at without a run.

Limits: a reviewer who opens every card can still judge badly. Planted errors show attention, not taste, and a reviewer that compares files by program can find them without judging the rest. What is recorded as the owner's words in `job.json` is written by an AI; the report to the owner therefore lists every such sentence. Whoever controls the repository's settings, or types under the owner's account, can go around the signatures.

## 7. Corrections and when they stop

A defect closes only when its gate ran again and did not find it. After two corrections that did not work, the cause must be written down before the next try; after three, the owner decides. The same limit holds for answer sheets that do not count. Only a line that the owner types on the pull request lifts it, for three more tries: `CONTINUE <issue ID>` or `CONTINUE review:<kind>`. Work on something else is not counted as a failed correction. Routine matters (spelling, answer keys, cropped or missing pictures, spacing, page numbers, replaced sources) go back to the producer without a question. Only the categories in `ownerQuestionCategories` reach the owner.

## 8. Handing over through the private repository

`production-gate.py bus EMPTY_DIR` writes the files of the private repository, with the commit of these rules pinned in its workflow. Teaching material lives there and never here.

| Step | By | Without the owner |
|---|---|---|
| Push of work to `claude/pack-<pack ID>` | Producer | yes, once the producer's GitHub access includes the private repository |
| Measure, prepare the review, write the handoff, set the label | Workflow (`production-step.py`) | yes |
| Start the next agent on its label, or on the comment that follows it | The agent's own GitHub trigger | yes, once the owner has set the trigger up |
| Bring over a file the producer could only put into Drive | Claude Code | up to the size limit of its Drive access |
| Decide what only the owner can decide, approve the file | Owner | no, on purpose |

The owner sets this up once: a private repository, access for both AIs, one trigger for each, the secret `CLASSDESK_SEAL_KEY`, and, where the plan offers it, a rule against force pushes to `claude/pack-*`. Until then the same folder and commands work by hand in any checkout, and the owner starts each agent. Neither AI can call the other directly; the repository is what they share.

If a check breaks down, the pull request says `NO RESULT`, the release status is red, and an earlier approval no longer shows. The workflow takes a packet only from the first line of its own unedited comment, because the lines below repeat words of the pack.

A review never starts from a comment's text. The label says whose turn it is, and `HANDOFF.md` says what is open.

## 9. Result codes

| Code | Meaning |
|---|---|
| `STA-01` | A file of the pack is missing, unreadable, of the wrong type or in the way of the record, or a gate could not finish |
| `STA-02` | A recorded blocker is open |
| `STA-03` | `state.json` claimed another result than the files show (`check --verify`) |
| `POL-01` | Wrong level scheme, levels, basis or policy commit |
| `POL-02` | A rule file was not read, or another version of it was |
| `DEC-01` | No request to execute, or a decision recorded as more than it is |
| `DEC-02` | A question for the owner is open, or is not one for the owner |
| `SRC-02` | A source or reference was found but not opened, or is missing |
| `SRC-03` | A word names no usable source or no place in it |
| `RGT-01` | The rights inventory is missing or incomplete |
| `RGT-02` | Something that is not cleared, or is reproduced, would enter the pack |
| `RGT-03` | Derived from, or in imitation of, an uncleared work |
| `EDU-01` | Words, roles, pages or activities do not fit the level scheme |
| `EDU-02` | Page count, added pages or homework pages |
| `EDU-03` | A worked example is missing in Levels A to C |
| `EDU-04` | An instructional role label on a student page |
| `EDU-05` | A word comes back at the next level with the same definition or example, or more words come back than the number the owner approved (Core §4.3) |
| `EDU-06` | A page does not say how much a child writes, or asks for more than its level writes |
| `ART-01` | The inventory is incomplete, or a picture is blocked |
| `ART-02` | A PDF was laid out before the pictures were approved |
| `ART-03` | A picture is not made, or is a drawing file instead of a finished picture |
| `ART-04` | Too small, blank, cut at the edge, or with a leftover piece |
| `ART-05` | A flat shape or icon instead of an illustration |
| `ART-06` | One picture for two words or two meanings |
| `PDF-01` | No PDF, in the wrong folder, not A4, or a font that is not embedded |
| `PDF-02` | A planned page or level is missing |
| `PLC-01` | A planned picture is missing, replaced, cut or covered, or an unplanned one is there |
| `PLC-02` | A picture is stretched, coarse or off the page |
| `BLD-01` | The planned worked example is not printed, or is the answer to an exercise item of its page |
| `BLD-02` | The manifest is wrong or describes another file |
| `BLD-03` | The file differs from the plan |
| `BLD-05` | Too few of the planned lines have room for a child's writing (only once the owner has approved the numbers) |
| `BLD-04` | A result of `worksheet-artifact-qa.py`, or that check could not run |
| `REV-01` | Other roles than the rules name, the producer reviews itself, or another reviewer answered |
| `REV-02` | A card, packet or sheet was changed or cannot be read |
| `REV-03` | A card was not opened or a question not answered |
| `REV-04` | No real observation, a repeated one, or a quote that is not there |
| `REV-05` | A planted error was passed |
| `REV-06` | The reviewer's app did not sign, or the workflow did not make the packet |
| `REV-07` | A review is open |
| `REV-08` | The review can be judged only by the workflow, which has the key |
| `REV-09` | A student page was passed without the run as the child of its level, or although that child gets stuck |
| `REV-10` | The reviewer rejected it |
| `CHG-01` | A page changed that the correction does not name |
| `LOP-01` | The cause is not written down after two failed corrections |
| `LOP-02` | Three tries did not work: the owner decides |
| `LOP-03` | An issue, packet or review of an earlier version was changed or removed |
| `REL-01` | The owner has not approved this exact file, or the rules it follows are still a proposal |

## 10. What stays outside

No program or AI here can print on paper, watch a child work, or give a legal opinion on commercial use. A pack that passes every gate is ready for the owner's decision; it is not certified by the gates.
