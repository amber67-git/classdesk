# ClassDesk — Pilot test of a real pack before the merge

Version 1.0 proposal. How to check one real worksheet pack with the rules and checkers of a candidate branch, privately, before that branch is merged. First use: **Pilot Test 001 — At the Restaurant**.

## 1. What a pilot is, and what it is not

- A pilot tries the candidate rules and the two checkers on a real pack, so that the owner can judge both the pack and the rules before approving the merge.
- Its basis is **one commit of the candidate branch**, not the approved `main`. Every run says so in its first line (`BASIS  PILOT …`) and in its last (`PILOT ON CANDIDATE RULES: …`), and the policy source check (SRC-01) stays `NOT CHECKED`.
- A pilot result is evidence for the owner's decision. It is never a release: a pack is not called final on a pilot, whatever the result.
- The official check comes after the owner has merged the branch: the same pack, `policyCommit` set to the commit of `main`, run with `--approved-ref origin/main`. Keep the two reports apart and name which is which.

## 2. What stays private

The repository is public. None of the following is committed, attached to the pull request, or pasted into a comment: the worksheet PDFs, the illustration files, the manifest of the real pack (it holds the answer data), the JSON report, console output (FAIL and REVIEW lines quote text from the pages), book pages or scans, the approved reference PDF and its `--measure` output, student names or work.

Work in a folder outside every git checkout, for example:

    ~/classdesk-private/pilot-001/
        pack/        the PDFs and the illustration folder, exactly as they would be delivered
        manifest.json
        earlier/     manifests of the two to four earlier packs, when they exist
        reports/     what the checker writes

The checker only reads the pack. Run it where the files already are: the owner's computer, or a private workspace the owner has given the files to. Do not copy the pack into a public or shared place in order to check it.

## 3. Pin the candidate commit

1. `git fetch origin curriculum/worksheet-governance-v1` (or the candidate branch named in the pull request), then `git rev-parse FETCH_HEAD`. Write the 40-character SHA down: it is the basis of this pilot.
2. `git checkout --detach <CANDIDATE_SHA>`.
3. `git status --porcelain -- curriculum docs/curriculum AGENTS.md .github/scripts/worksheet-qa.py .github/scripts/worksheet-artifact-qa.py` prints nothing. A checkout with edited rule files or an edited checker is not that commit, and the run will say so.
4. Install the two libraries at the versions CI pins (`.github/workflows/worksheet-qa.yml`): `python3 -m venv ~/classdesk-private/venv`, activate it, `python -m pip install Pillow==11.3.0 PyMuPDF==1.26.6`.
5. `python3 .github/scripts/worksheet-qa.py --self-test` passes. If it does not, stop: the checkout is not the candidate.

## 4. Describe the pack

Write `manifest.json` in the format of [`curriculum/README.md`](../../curriculum/README.md), with `policyCommit` set to the candidate SHA of step 3. The manifest is where the pack says what each page is; the checker then looks for exactly that in the files. `sha256sum pack/*.pdf` gives the file hashes. Record the reviews a person has really made, with their evidence, and leave the others `NOT CHECKED`: the run still measures every file.

Say which contract the pack follows. A complete pack (one PDF with the Teacher Guide, the level modules and the activity material) is described with `"schemaVersion": 2` and the fields under "Complete pack" in that README; split working files are described without it. Every run prints the contract in an `INFO  contract ·` line, and a split-pack run adds that it cannot certify a complete-pack export. Name a pilot file with a status its evidence supports — `Draft`, `Under_Review` or `Revised`; `Verified` is refused in a pilot, because a pilot is not a check against the approved branch.

## 5. Run

    python3 .github/scripts/worksheet-qa.py ~/classdesk-private/pilot-001/manifest.json
    python  .github/scripts/worksheet-artifact-qa.py ~/classdesk-private/pilot-001/manifest.json \
            --dir ~/classdesk-private/pilot-001/pack \
            --candidate-ref <CANDIDATE_SHA> \
            --previous ~/classdesk-private/pilot-001/earlier/*.json \
            --json ~/classdesk-private/pilot-001/reports/pilot-001.json

Leave `--previous` out when there is no earlier manifest; the run then says that earlier packs were not compared.

Reading the result:

- **BASIS** must read `PILOT — rules of the candidate … at commit <CANDIDATE_SHA>`. Anything else means the run is not this pilot.
- **FAIL**: a measured fact breaks a written rule. Either the pack is corrected and re-exported, or — when the rule is what is wrong — the finding goes to the owner as a proposed rule change. A failure is never silenced to get a clean run.
- **REVIEW**: a warning sign, or something the checker could not recognise with certainty. Each one is resolved before final approval: the file is corrected, or a person looks at the named page and the decision is recorded (in `reviews`, or as a page `allow` with its `allowReason` for an owner-approved exception).
- **HUMAN**: the standing questions no file answers. They are answered by a reviewer who did not make the pack.
- **EVIDENCE**: one line per check, the measured result beside the recorded human one.

To measure the style tokens of the approved reference (Design System, "Style tokens"), run `python .github/scripts/worksheet-artifact-qa.py --measure <approved Wolf PDF>` in the same private place. Its output quotes text from the file and stays private; only the resulting token values (font, size, colour, spacing) are proposed to the owner.

## 6. Independent review

The automated run is one of two parts. The other is a review by someone who did not produce the pack — the roles are in [AI_OPERATING_MODEL.md](AI_OPERATING_MODEL.md) — covering what the HUMAN lines ask: the book source, meaning and part of speech, level fit, handwriting room, what each picture shows, a printed duplex proof. Each answer is recorded as PASS, FAIL or NOT CHECKED with what was looked at. A person's PASS does not cancel a measured FAIL, and a clean run does not replace the review.

## 7. What may be reported in the pull request

Only this summary. No page text, no answers, no file, no screenshot of a page.

```
Pilot Test: 001 — At the Restaurant
Basis: PILOT on candidate branch <name> at <CANDIDATE_SHA> — not a check against the approved main
Checker: worksheet-qa.py and worksheet-artifact-qa.py at the same commit; PyMuPDF <version>, Pillow <version>
Contract: complete pack (schemaVersion 2) / legacy split pack (schemaVersion 1)
Files checked: <number of PDFs>, <total pages>; illustration files: <number>
Earlier packs compared: <number> / none
Measured: FAIL <number> — codes and page numbers
          REVIEW <number> — codes and page numbers; resolved <number>, open <number>
Evidence per check: <ID> automated <result> · person <result>   (one line per check)
Independent review: by <role>, on <date>; checks answered <number> of <number>
Rules the pilot showed to be wrong or unclear: <proposal for the owner, or none>
Not checked, and why:
Status: PILOT ONLY — not a release. Official check after the merge: pending
```

## 8. After the pilot

- A change to a rule or to a checker goes into the pull request; rerun the pilot on the new candidate commit and report both SHAs.
- The owner decides on the merge after seeing the pack, the pilot report and the independent review.
- After the merge: fetch `main`, set `policyCommit` to its commit, and run the official check with `--approved-ref origin/main`. Only that report can support calling the pack final.
