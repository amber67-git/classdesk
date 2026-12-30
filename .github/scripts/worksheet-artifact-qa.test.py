"""Regression test for worksheet-artifact-qa.py on synthetic packs.

    python .github/scripts/worksheet-artifact-qa.test.py [--keep FOLDER]

Builds three clean packs (Wolf, Float or Sink, At the Restaurant) that must pass, then rebuilds
each with one deliberate fault at a time. A fault counts as caught only when the checker reports
the expected code, so a pack that fails for some unrelated reason does not hide a blind check.

The same three units are then built as complete packs (schemaVersion 2: one PDF with the Teacher
Guide, the student pages and answer key of each level, and the shared activity material), clean and
with the faults of that contract. The legacy split packs above stay as they were.
"""
import contextlib
import importlib.util
import io
import json
import multiprocessing
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


artifact, fixtures = load("worksheet-artifact-qa"), load("worksheet-fixtures")
REVIEWS = {i: {"status": "PASS", "evidence": "synthetic fixture only"} for i in artifact.RULES["requiredReviewIds"]}

PLAN = "MANIFEST: VOC-01: vocabulary plan: "
# fault → the code the checker must report ("MANIFEST: …" = caught by the manifest rules before any file is opened)
FAULTS = {
    "five-words": "MANIFEST: AB: core words",
    "de-split-7-5": "MANIFEST: DE: words per page",
    "three-homework-pages": "MANIFEST: AB: homework pages",
    "three-task-types": "MANIFEST: AB: task diversity",
    "cutout-on-even": "MANIFEST: cutout requires recto and blank back",
    "bad-file-name": "MANIFEST: filename",
    "menu-split": "MANIFEST: menu pairing",
    "picture-file-missing": "VOC-02/asset-missing",
    "picture-broken": "VOC-02/asset-broken",
    "picture-blank": "VOC-02/asset-blank",
    "picture-reused": "VOC-02/asset-reused",
    "picture-cropped": "IMG-01/asset-edge",
    "picture-stretched": "IMG-01/aspect",
    "picture-off-page": "IMG-01/off-page",
    "picture-covered": "IMG-01/clipped-or-covered",
    "picture-missing-on-page": "VOC-02/asset-not-placed",
    "word-missing-on-page": "VOC-01/word-missing-on-page",
    "homework-label-black": "HW-02/homework-label-color",
    "homework-title-black": "HW-02/homework-title-color",
    "classwork-label-red": "HW-02/classwork-label-color",
    "homework-label-missing": "HW-02/homework-label-missing",
    "homework-duplicate": "HW-01/duplicate-page",
    "blank-has-footer": "CUT-01/blank-not-blank",
    "blank-has-hairline": "CUT-01/blank-not-blank",
    "blank-has-white-text": "CUT-01/blank-not-blank",
    "task-page-missing": "MANIFEST: AB: task page is not a content page of its file",
    "homework-task-in-other-file": "VAR-01/homework-page-without-task",
    "homework-word-only-in-sentence": "HW-02/homework-label-missing",
    "homework-word-bold-in-sentence": "HW-02/homework-label-missing",
    "text-outside-page": "TYPO-01/text-off-page",
    "picture-reused-other-spelling": "VOC-02/asset-reused",
    "answer-not-taught": "VOC-03/answer-not-taught",
    "vocabulary-page-unmarked": "VOC-01/vocabulary-pages",
    "blank-back-missing": "PDF-02/page-count",
    "file-changed-after-manifest": "PDF-02/sha256",
    "undeclared-pdf": "PDF-02/undeclared-file",
    "pdf-tail-cut": "PDF-01/damaged",
    "not-a-pdf": "PDF-01/open",
    "letter-size": "PDF-01/page-size",
    "font-not-embedded": "PDF-01/font-not-embedded",
    "font-shrunk": "TYPO-01/style-token",
    "text-off-page": "TYPO-01/text-off-page",
    "text-overlap": "TYPO-01/text-overlap",
    "text-covered": "TYPO-01/text-covered",
    "box-overflow": "TYPO-01/box-overflow",
    "answer-outside-bank": "VOC-03/answer-not-in-word-bank",
    "word-bank-untaught": "VOC-03/word-bank-outside-taught-words",
    "prompt-not-printed": "VOC-03/prompt-not-on-page",
    "answer-in-prompt": "VOC-03/answer-shown-in-prompt",
    "task-without-answer-data": "VOC-03/answer-data-missing",
    "word-bank-duplicate": "VOC-03/word-bank-duplicate",
    "word-bank-not-printed": "VOC-03/word-bank-not-on-page",
    "answer-repeated": "VOC-03/answer-repeated",
    "homework-page-without-task": "VAR-01/homework-page-without-task",
    "homework-page-not-marked": "HW-01/page-map-mismatch",
    "homework-label-on-classwork": "HW-02/homework-label-unexpected",
    "homework-title-changed": "HW-02/homework-title-missing",
    "label-size-varies": "TYPO-01/label-inconsistent",
    "text-on-picture": "TYPO-01/text-on-image",
    "missing-glyph": "PDF-01/missing-glyph",
    "content-page-empty": "PDF-01/empty-page",
    "pdf-file-missing": "PDF-02/file-missing",
    "exception-without-reason": "MANIFEST: page exception without allowReason",
    "topic-not-declared": "MANIFEST: weekly topic missing",
    "topic-missing": "HDR-01/topic-missing",
    "topic-size-varies": "HDR-01/topic-inconsistent",
    "topic-moved": "HDR-01/topic-inconsistent",
    "name-date-two-lines": "HDR-01/name-date-line",
    "name-date-left": "HDR-01/name-date-line",
    "name-date-missing": "HDR-01/name-date-missing",        # no trace of the fields on a learning page: a failure, not a question
    "vocabulary-word-above-picture": "VOC-01/study-layout",
    "vocabulary-picture-right": "VOC-01/study-layout",
    "vocabulary-picture-size-varies": "VOC-01/study-layout",
    "color-on-standard-page": "MODE-01/color-on-standard-page",
    "extra-asset-missing": "AST-01/asset-missing",
    "extra-asset-not-placed": "AST-01/asset-not-placed",
    # A page saved turned a quarter is judged as the reader sees it, like any other page.
    "turned-vocabulary-picture-right": "VOC-01/study-layout",
    "turned-topic-moved": "HDR-01/topic-inconsistent",
    "turned-name-date-left": "HDR-01/name-date-line",
    # The recorded vocabulary plan (Core §4.1): an incomplete or self-contradicting record, and a pack that owes one and has none.
    "plan-target-missing": PLAN + "AB: every core word needs exactly one target",
    "plan-challenge-assessed": PLAN + "DE: a Challenge target is optional: not assessment-eligible, no required spelling",
    "plan-review-without-history": PLAN + "AB: a review target names the earlier packs in reviewHistory; a new target, or one with unknown history, has none",
    "plan-id-two-senses": PLAN + "target id wolf.n.01 stands for another lemma, sense or part of speech in another level",
    "plan-rationale-missing": PLAN + "AB: difficulty rationale",
    "plan-missing-when-required": "MANIFEST: VOC-01: vocabulary plan missing: packs from 2026-12 W04 on record it (Core §4.1); without it VOC-01, VOC-03, LVL-01 are NOT CHECKED, not PASS",
}
# The restaurant pack already has a page without the topic (its menu), so a second one proves nothing there.
# A shortened topic needs a topic of several words.
ONLY = {"menu-split": {"restaurant"}, "homework-task-in-other-file": {"restaurant"}, "page-purpose-left-out": {"wolf", "float"}, "topic-in-body-only": {"wolf", "float"},
        "topic-shortened": {"float", "restaurant"}}
# The plan lives in the manifest alone, so one unit carries its faults (the id in the expected line is a Wolf word).
PLAN_VARIANTS = ("plan-target-missing", "plan-challenge-assessed", "plan-review-without-history", "plan-id-two-senses", "plan-rationale-missing", "plan-missing-when-required",
                 "plan-mix-differs", "plan-mix-reason-recorded", "plan-topic-spelling", "plan-study-slot-from-topic", "plan-absent", "plan-recorded-when-required")
ONLY.update({k: {"wolf"} for k in PLAN_VARIANTS})
# Warning signs: the pack must NOT fail, and the named line must be handed to a person.
FLAGS = {
    "picture-low-resolution": "IMG-01/low-ppi",
    "same-page-two-levels": "LVL-01/same-page-in-two-levels",
    "text-near-edge": "TYPO-01/text-near-edge",
    "exception-recorded": "HW-02/homework-label-color",
    # Recognition is uncertain, so a person decides before approval: the words are there but not as fields, the
    # fields are there but not in the header, or the header carries only part of the topic.
    "name-date-without-rule": "HDR-01/name-date-uncertain",
    "name-date-at-foot": "HDR-01/name-date-uncertain",
    "topic-shortened": "HDR-01/topic-uncertain",
    # The body can be read, but where the header should be there are only shapes or a picture: it may be there, unreadable.
    "topic-as-outlines": "HDR-01/header-not-readable",
    "name-date-as-picture": "HDR-01/header-not-readable",
    "inline-picture": "AST-01/picture-not-identified",
    "three-families": "VAR-01/below-family-recommendation",
    "undeclared-picture": "AST-01/undeclared-picture",
    "five-families": "VAR-01/below-family-target",
    "same-name-pair": "VAR-01/same-name-two-skills",
    "page-purpose-left-out": "HDR-01/topic-not-on-activity-page",
    "topic-in-body-only": "HDR-01/topic-not-on-activity-page",
    "newspaper-mode-page": "MODE-01/non-standard-mode-on-learning-page",
    # The mix of roles is a planning default, never a quota: another mix is shown to a person, with or without its reason.
    "plan-mix-differs": "VOC-01/mix-differs-from-planning-default",
    "plan-mix-reason-recorded": "VOC-01/mix-differs-from-planning-default",
    "plan-topic-spelling": "VOC-03/topic-spelling-required",
    "plan-study-slot-from-topic": "VOC-01/study-slot-not-from-book",
}
if fixtures.SAME_NAME is None:                  # no such pair in the registry today: main() still tests the warning with made-up names
    del FLAGS["same-name-pair"]
if fixtures.SIBLING is None:                    # no two activities share a family today: the manifest self-test still covers the count
    del FLAGS["three-families"]
# Variants that are not faults: the pack must come out like the clean pack, plus the flags named here.
# A pack dated before the plan is owed may leave it out; a pack dated in the first week it is owed passes with it.
MUST_PASS = {"korean-meaning-lines": set(), "vocabulary-page-saved-turned": {"IMG-01/rotated"}, "name-date-drawn-rule": set(),
             "plan-absent": set(), "plan-recorded-when-required": set(),
             # A split pack's Teacher Guide is its own file: a role label there is not a label on a student page.
             # Its page has no weekly topic and states no purpose, which is handed to a person as on any such page.
             "role-label-in-split-teacher-guide": {"HDR-01/page-purpose-not-stated", "HDR-01/topic-not-on-activity-page"}}

# ---- the complete pack (schemaVersion 2) ---------------------------------------------------------
NAME, COUPLED = "MANIFEST: filename", "MANIFEST: a language level is not a grade or an age: record age and grade suitability per task, with evidence"
CP_FAULTS = {
    # the file name: numeric month, week W01–W05 of the month, exactly one lifecycle status
    "cp-bad-month": NAME, "cp-month-as-word": NAME, "cp-bad-week": NAME, "cp-week-without-w": NAME, "cp-bad-status": NAME, "cp-two-statuses": NAME,
    "cp-no-status": NAME, "cp-split-name": NAME,
    # a status is a claim about evidence
    "cp-status-mismatch": "MANIFEST: lifecycle: the file name carries another status than pack.lifecycle.status",
    "cp-verified-without-evidence": "MANIFEST: lifecycle: Verified needs recorded evidence: educationalReview, technicalCheck, artifactSha256",
    "cp-verified-with-evidence": "MANIFEST: lifecycle: Verified needs the measured template; the style tokens are only proposed",
    "cp-publication-without-rights": "MANIFEST: lifecycle: Publication_Ready needs cleared rights for its distribution scope",
    # identity
    "cp-pack-id-missing": "MANIFEST: pack id: a stable ASCII id is required",
    "cp-edition-missing": "MANIFEST: edition: id, kind and version",
    "cp-dependency-missing": "MANIFEST: dependency status",
    "cp-rights-not-a-status": "MANIFEST: rights: one status per scope; unknown is a status, cleared is a claim",
    "cp-duplicate-item-id": "MANIFEST: item IDs: every task needs its own stable id",
    "cp-item-id-missing": "MANIFEST: item IDs: every task needs its own stable id",
    "cp-duplicate-segment-id": "MANIFEST: print segment IDs: every segment needs its own stable id",
    "cp-module-id-duplicate": "MANIFEST: module IDs: every level needs its own stable moduleId",
    "cp-asset-id-missing": "MANIFEST: asset IDs: every core-word illustration needs a stable assetId, one per file",
    # the page map
    "cp-stale-range": "MANIFEST: print segment range is stale: it differs from the pages the segment lists",
    "cp-bookmark-not-named": "MANIFEST: bookmark: every print segment names its PDF bookmark",
    "cp-guide-not-first": "MANIFEST: complete pack order: one General Teacher Guide, first",
    "cp-answer-key-missing": "MANIFEST: answer key: every level has exactly one teacher-only answer key segment",
    "cp-mixed-orientation": "MANIFEST: mixed orientation in one print segment",
    "cp-facing-pair-wrong": "MANIFEST: facing pair: left is an even local page and right the next page of the same print segment, neither blank, with its purpose",
    "cp-two-files": "MANIFEST: complete pack: exactly one PDF",
    "cp-in-legacy-manifest": "MANIFEST: complete-pack fields in a legacy manifest: declare schemaVersion 2; nothing is converted silently",
    "cp-menu-simplex": "MANIFEST: menu: its outside and inside are the two sides of one sheet, so its print segment cannot be simplex",
    "cp-asset-two-spellings": "MANIFEST: asset IDs: every core-word illustration needs a stable assetId, one per file",
    # an answer key is read for its own level, and a blank page is never a learning page
    "cp-shared-key-page-without-level": "MANIFEST: answer key: in a segment shared by levels, every key page names its level",
    "cp-key-page-for-other-level": "MANIFEST: answer key: a page is marked for a level its segment does not cover",
    "cp-blank-teacher-page-as-vocabulary": "MANIFEST: teacher segment: every page carries the purpose of its section",
    "cp-blank-page-as-vocabulary": "VOC-01/vocabulary-pages",
    # teacher-only pages stay out of the student ranges and out of the counts
    "cp-answer-page-in-student-range": "MANIFEST: teacher-only page inside a student print range",
    "cp-homework-on-teacher-page": "MANIFEST: teacher-only page counted as a student learning page",
    "cp-task-on-teacher-page": "MANIFEST: teacher-only page counted as a student learning page",
    "cp-task-wrong-level": "MANIFEST: AB: task page is not marked for this level",
    # language level, thinking, age and grade are four different things
    "cp-grade-on-level": COUPLED, "cp-cefr-on-task": COUPLED,
    "cp-grade-without-evidence": "MANIFEST: AB: grade suitability is unknown, or names a jurisdiction, the grades and the evidence",
    "cp-age-without-evidence": "MANIFEST: AB: age suitability is unknown, or a range of whole years with its evidence",
    "cp-target-missing": "MANIFEST: AB: learning targets: every task records its language target and its cognitive operation, separately",
    # what only the file itself shows
    "cp-bookmark-missing": "PDF-02/bookmark-missing",
    "cp-bookmark-stale": "PDF-02/bookmark-stale",
    "cp-teacher-label-on-student-page": "VOC-03/teacher-content-on-student-page",
    "cp-key-copy-in-student-range": "VOC-03/teacher-content-on-student-page",
    "cp-parent-note": "PDF-02/parent-note-in-pdf",
    "cp-shared-prop-duplicated": "ACT-01/shared-page-duplicated",
    "cp-portrait-page-in-landscape-range": "PDF-01/page-size",
}
CP_FLAGS = {
    "cp-keys-at-end": "PDF-02/answer-key-placement",
    "cp-print-table-stale": "PDF-02/print-table-range-not-found",
    "cp-answer-missing-on-key": "VOC-03/answer-not-on-answer-key",
    "cp-shared-key-answer-missing": "VOC-03/answer-not-on-answer-key",      # the key of C, in the same segment, prints that answer: it is not the key of A/B
    "cp-teacher-page-not-marked": "PDF-02/teacher-page-not-marked",
}
# Faults of the split pack, built into a complete pack: the rules of the student pages are the same rules there.
CP_SPLIT = ("five-words", "three-homework-pages", "topic-missing", "name-date-missing", "homework-label-black", "homework-duplicate", "picture-missing-on-page",
            "color-on-standard-page", "answer-in-prompt", "blank-has-footer", "blank-back-missing", "letter-size", "file-changed-after-manifest",
            "plan-missing-when-required")           # dated in the week the plan is owed, in the name shape of a complete pack
CP_FAULTS.update({"cp+" + k: FAULTS[k] for k in CP_SPLIT})
# "cp" is the clean complete pack. The others are not faults either: language target and thinking are recorded apart,
# and "not assessed" is a valid answer for age and grade.
# A second sheet of the same cards inside one print segment is not a copy made for another level: nothing is measured against it.
# A standalone pack has no book, so a study slot filled from the topic is not an exception there.
CP_MUST_PASS = {"cp": set(), "cp-targets-differ": set(), "cp-age-grade-unknown": set(), "cp-age-grade-recorded": set(), "cp-card-sheet-twice-in-one-segment": set(),
                "cp-plan-topic-word-standalone": set()}
# No cut-out lies on an even page of a file that is printed as one job, so the Float or Sink flag of the split pack is not raised.
CP_CLEAN_FLAGS = {"wolf": set(), "float": set(), "restaurant": {"HDR-01/topic-not-on-activity-page"}}
CP_ONLY = {"restaurant"}                        # one unit carries the faults of the contract; the clean pack is built for all three
FAULTS.update(CP_FAULTS)
FLAGS.update(CP_FLAGS)
MUST_PASS.update(CP_MUST_PASS)
ONLY.update({k: CP_ONLY for k in [*CP_FAULTS, *CP_FLAGS] + [k for k in CP_MUST_PASS if k != "cp"]})
# ---- the A–F level scheme (af-v1): six levels, eight instructional pages each with two homework pages, three activity bands ----
AF_FAULTS = {
    "af-three-words": "MANIFEST: A: core words",
    "af-seven-student-pages": "MANIFEST: student segment: each level has exactly 8 instructional pages, blank backs not counted",
    "af-nine-student-pages": "MANIFEST: student segment: each level has exactly 8 instructional pages, blank backs not counted",
    "af-ten-pages-unrecorded": "MANIFEST: student segment: each level has exactly 8 instructional pages, blank backs not counted",
    "af-three-homework-pages": "MANIFEST: A: homework pages",
    "af-one-homework-page": "MANIFEST: A: homework pages",
    "af-band-missing": "MANIFEST: activity pack: activity material for each band: AB, CD, EF",
    "af-activity-without-band": "MANIFEST: activity segment: it names its activity band (AB, CD, EF), or the bands that share it",
    "af-unknown-band": "MANIFEST: activity segment: it names its activity band (AB, CD, EF), or the bands that share it",
    "af-unknown-scheme": "MANIFEST: level scheme: unknown; a manifest names a scheme of worksheet-rules.json, or none for a legacy AB / C / DE pack",
    "af-scheme-not-declared": "MANIFEST: level keys",
    "af-band-on-student-segment": "MANIFEST: activity band: only an activity segment names a band",
    "af-level-on-activity-segment": "MANIFEST: print segment level: the teacher guide and the activity pack belong to no single level",
    "af-grade-as-level-key": "MANIFEST: a language level is not a grade or an age: record age and grade suitability per task, with evidence",
    "af-role-label-on-student-page": "VOC-01/role-label-on-student-page",
    "af-unknown-history-with-packs": PLAN + "A: a review target names the earlier packs in reviewHistory; a new target, or one with unknown history, has none",
    "role-label-on-student-page": "VOC-01/role-label-on-student-page",      # the same rule on a legacy split pack
    # The study layout of every A–F level: picture cards on A and B, a list with the picture on the left from C on.
    "af-a-word-above-picture": "VOC-01/study-layout",
    "af-b-word-above-picture": "VOC-01/study-layout",
    "af-c-picture-right": "VOC-01/study-layout",
    "af-d-picture-right": "VOC-01/study-layout",
    "af-e-picture-right": "VOC-01/study-layout",
    "af-f-picture-right": "VOC-01/study-layout",
    "af-f-split-7-5": "MANIFEST: F: words per page",
}
AF_FLAGS = {"af-plan-mix-differs": "VOC-01/mix-differs-from-planning-default"}
# The clean A–F pack on every unit; history recorded as unknown; one prop shared by all bands; a role label on a teacher page.
AF_MUST_PASS = {"af": set(), "af-history-unknown": set(), "af-prop-shared-by-all-bands": set(), "af-ten-pages-recorded": set(), "cp-role-label-in-teacher-guide": set()}
FAULTS.update(AF_FAULTS)
FLAGS.update(AF_FLAGS)
MUST_PASS.update(AF_MUST_PASS)
ONLY.update({k: {"wolf"} for k in [*AF_FAULTS, *AF_FLAGS] + [k for k in AF_MUST_PASS if k not in ("af", "cp-role-label-in-teacher-guide")]})
ONLY["cp-role-label-in-teacher-guide"] = CP_ONLY
# The Float or Sink pack has a cut-out sheet in its second level, on an even page of the whole file.
# The restaurant menu is a role-play prop without the weekly topic: correct, and confirmed by a person.
CLEAN_FLAGS = {"wolf": set(), "float": {"CUT-01/global-parity"}, "restaurant": {"HDR-01/topic-not-on-activity-page"}}


def reported(rep):
    return {x["code"] if x["code"] != "MANIFEST" else "MANIFEST: " + x["message"] for x in rep.fail}


def one(job):
    """Build one pack and check it. Returns the lines that describe what went wrong, if anything."""
    base, unit, fault = job
    folder = Path(base) / unit / (fault or "clean")
    rep = artifact.run(fixtures.build(folder, unit, fault, REVIEWS), folder)
    fails, flags = reported(rep), {x["code"] for x in rep.review}
    if fault in ("cp", "af"):
        pages = sum(f["pages"] for f in json.loads((folder / "manifest.json").read_text())["files"])
        print(f"{unit}: clean {'A–F ' if fault == 'af' else ''}complete pack, {pages} pages — {len(rep.fail)} failures, {len(rep.review)} flagged for review", flush=True)
    if fault in MUST_PASS:
        # The A–F pack carries no menu prop and is printed by its ranges, so no unit has a standing flag.
        want = (set() if fault.startswith("af") else (CP_CLEAN_FLAGS if fault.startswith("cp") else CLEAN_FLAGS)[unit]) | MUST_PASS[fault]
        return [f"{unit} · {fault}: {x['code']} {x['where']}: {x['message']}" for x in rep.fail] + (
            [] if flags == want else [f"{unit} · {fault}: flagged {sorted(flags)}, expected {sorted(want)}"])
    if fault is None:
        pages = sum(f["pages"] for f in json.loads((folder / "manifest.json").read_text())["files"])
        print(f"{unit}: clean pack, {pages} pages — {len(rep.fail)} failures, {len(rep.review)} flagged for review", flush=True)
        out = [f"{unit} clean pack: {x['code']} {x['where']}: {x['message']}" for x in rep.fail]
        if flags != CLEAN_FLAGS[unit]:
            out.append(f"{unit} clean pack: flagged {sorted(flags)}, expected {sorted(CLEAN_FLAGS[unit])}")
        return out
    if fault in FLAGS:
        return [] if not fails and FLAGS[fault] in flags else [f"{unit} · {fault}: expected only a review flag {FLAGS[fault]}, got failures {sorted(fails)} and flags {sorted(flags)}"]
    return [] if FAULTS[fault] in fails else [f"{unit} · {fault}: expected {FAULTS[fault]}, got {sorted(fails) or 'no failure'}"]


def main():
    keep = Path(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "--keep" else None
    with tempfile.TemporaryDirectory() as tmp:
        base = keep or Path(tmp)
        jobs = [(str(base), unit, fault) for unit in fixtures.UNITS for fault in [None, *FAULTS, *FLAGS, *MUST_PASS] if unit in ONLY.get(fault, fixtures.UNITS)]
        try:                                    # the packs are independent, so build and check them side by side
            with multiprocessing.get_context("fork").Pool() as pool:
                results = pool.map(one, jobs)
        except (ValueError, OSError):
            results = [one(j) for j in jobs]
        problems = [line for r in results for line in r]
        missed = sum(1 for j, r in zip(jobs, results) if j[2] and j[2] not in MUST_PASS and r)
        # The command line is what people run: its exit code and report file must agree with the library.
        cli = [sys.executable, str(HERE / "worksheet-artifact-qa.py")]
        good, bad = base / "wolf" / "clean", base / "wolf" / "homework-label-black"
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--json", str(good / "report.json")], capture_output=True, text=True)
        if out.returncode != 0 or "MEASURED CHECKS PASS" not in out.stdout or "HUMAN" not in out.stdout or json.loads((good / "report.json").read_text())["fail"]:
            problems.append("command line: clean pack did not pass\n" + out.stdout[-600:] + out.stderr[-600:])
        out = subprocess.run(cli + [str(bad / "manifest.json"), "--dir", str(bad)], capture_output=True, text=True)
        if out.returncode != 1 or "NOT READY" not in out.stdout:
            problems.append("command line: faulty pack did not fail\n" + out.stdout[-600:] + out.stderr[-600:])
        # A report file must never replace a file of the pack.
        before = (good / "manifest.json").read_bytes()
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--json", str(good / "manifest.json")], capture_output=True, text=True)
        if out.returncode != 2 or (good / "manifest.json").read_bytes() != before:
            problems.append("command line: --json pointed at the manifest was not refused\n" + out.stdout[-600:] + out.stderr[-600:])
        try:                                    # the same file under a second name (a hard link)
            (good / "second-name.json").hardlink_to(good / "manifest.json")
        except (OSError, AttributeError):
            pass
        else:
            out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--json", str(good / "second-name.json")], capture_output=True, text=True)
            if out.returncode != 2 or (good / "manifest.json").read_bytes() != before:
                problems.append("command line: --json pointed at a hard link of the manifest was not refused\n" + out.stdout[-600:] + out.stderr[-600:])
            (good / "second-name.json").unlink()
        wolf = json.loads((good / "manifest.json").read_text())
        extra = good / wolf["extraAssets"][0]["asset"]         # a picture outside the word lists is an input too
        before = extra.read_bytes()
        try:
            (good / "second-name.json").hardlink_to(extra)
        except (OSError, AttributeError):
            pass
        else:
            out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--json", str(good / "second-name.json")], capture_output=True, text=True)
            if out.returncode != 2 or extra.read_bytes() != before:
                problems.append("command line: --json pointed at a hard link of an extra picture was not refused\n" + out.stdout[-600:] + out.stderr[-600:])
            (good / "second-name.json").unlink()

        # Evidence: every check gets one line with what the files showed and what a person recorded.
        shown = {e["id"]: (e["automated"], e["person"]) for e in artifact.run(wolf, good).evidence}
        if (list(shown) != artifact.RULES["requiredReviewIds"] or shown["HDR-01"] != ("PASS", "PASS") or shown["HWS-01"] != ("NOT CHECKED", "PASS")
                or shown["TPL-01"][0] != "NOT CHECKED" or shown["SRC-01"][0] != "NOT CHECKED"):
            problems.append(f"evidence: clean pack gave {shown}")
        # One name under two activity IDs is handed to a person. Tested with made-up names, so the
        # warning stays covered when the registry has no such pair of its own.
        ab = [t for t in wolf["levels"]["AB"]["tasks"] if t["type"] in artifact.qa.LIVE.name]
        pair = next(((a, b) for a in ab for b in ab if a["type"] != b["type"] and a["family"] != b["family"]), None)
        names = artifact.qa.LIVE.name
        kept = dict(names)
        if pair is None:
            problems.append("same name: the synthetic pack has no two activities to rename")
        else:
            names[pair[0]["type"]] = names[pair[1]["type"]] = "synthetic shared name"
            try:
                rep = artifact.run(wolf, good)
            finally:
                names.clear()
                names.update(kept)
            if rep.fail or "VAR-01/same-name-two-skills" not in {x["code"] for x in rep.review}:
                problems.append(f"same name: failures {sorted(reported(rep))}, flags {sorted(x['code'] for x in rep.review)}")
            if "VAR-01/same-name-two-skills" in {x["code"] for x in artifact.run(wolf, good).review}:
                problems.append("same name: the warning is still there with the real names")
            # When the pair is what lifts the level over the minimum of exercise types, the line says so.
            # (Dropping exercises leaves homework pages without a task; only the wording of this line matters here.)
            few = json.loads(json.dumps(wolf))
            keep = [pair[0], pair[1]] + [t for t in few["levels"]["AB"]["tasks"] if t["type"] not in (pair[0]["type"], pair[1]["type"])]
            least = artifact.RULES["minDistinctTaskTypes"]
            size = next((n for n in range(len(keep), 1, -1) if artifact.qa.distinct_tasks(keep[:n]) == least), None)
            if size is None:
                problems.append("same name: the synthetic pack cannot be cut down to the minimum of exercise types")
            else:
                few["levels"]["AB"]["tasks"] = keep[:size]
                names[pair[0]["type"]] = names[pair[1]["type"]] = "synthetic shared name"
                try:
                    said = [x["message"] for x in artifact.run(few, good).review if x["code"] == "VAR-01/same-name-two-skills"]
                finally:
                    names.clear()
                    names.update(kept)
                if not any(f"counted as one activity the level has {least - 1} distinct exercise types, below the minimum of {least}" in x for x in said):
                    problems.append(f"same name: a pair that decides the minimum was reported as {said}")

        # A page says whose it is with `level`, or with `levels` when levels share it: both forms count the same.
        def pages_of(m):
            return [p for s in m["printSegments"] for p in s["pages"]]
        hw = wolf["levels"]["AB"]["homework"][0]["page"]
        shared = json.loads(json.dumps(wolf))
        del pages_of(shared)[hw - 1]["level"]
        pages_of(shared)[hw - 1]["levels"] = ["AB"]
        rep = artifact.run(shared, good)
        if rep.fail or {x["code"] for x in rep.review} != CLEAN_FLAGS["wolf"]:
            problems.append(f"page levels: a homework page marked with levels gave {sorted(reported(rep))} {sorted(x['code'] for x in rep.review)}")
        pages_of(shared)[hw - 1]["levels"] = ["AB", "C"]       # C does not list it as homework
        if "HW-01/page-map-mismatch" not in reported(artifact.run(shared, good)):
            problems.append("page levels: a homework page shared with a level that does not list it was accepted")
        del pages_of(shared)[hw - 1]["levels"]
        if not any(x.startswith("MANIFEST: AB: homework page is not marked for this level") for x in reported(artifact.run(shared, good))):
            problems.append("page levels: a homework page that names no level was accepted")

        # An ordinary page whose purpose is left out is not measured as a learning page: a person is told so,
        # also when the topic stands in the body only or the Name and Date line is missing.
        for variant, drop in (("clean", None), ("topic-missing", "HDR-01/topic-missing"), ("name-date-missing", "HDR-01/name-date-missing")):
            folder = base / "wolf" / variant
            m = json.loads((folder / "manifest.json").read_text())
            before = artifact.run(m, folder)
            if drop is None:
                n = next(i for i, p in enumerate(pages_of(m)) if p.get("kind") == "normal" and p.get("purpose") == "classwork")
            else:
                at = next((x["where"] for x in before.fail + before.review if x["code"] == drop), None)
                if at is None:
                    problems.append(f"page purpose: {variant} did not report {drop}")
                    continue
                n = int(at.split(" p.")[1].split()[0]) - 1
            del pages_of(m)[n]["purpose"]
            rep = artifact.run(m, folder)
            here = {x["code"] for x in rep.review if x["where"].endswith(f" p.{n + 1}")}
            want = {"HDR-01/page-purpose-not-stated"} | ({"HDR-01/topic-not-on-activity-page"} if variant == "topic-missing" else set())
            # (Unmarking a homework page breaks the homework map too; only this page's header results matter here.)
            if not want <= here or any(x["code"].startswith("HDR-01/") and x["where"].endswith(f" p.{n + 1}") for x in rep.fail):
                problems.append(f"page purpose · {variant}: page {n + 1} flagged {sorted(here)}, expected {sorted(want)}; failures {sorted(reported(rep))}")

        # Fewer families than recommended is for a person, with the recorded teaching reason beside it; never a failure.
        if "three-families" in FLAGS:
            folder = base / "wolf" / "three-families"
            m = json.loads((folder / "manifest.json").read_text())
            low = lambda r: {x["where"]: x["message"] for x in r.review if x["code"] == "VAR-01/below-family-recommendation"}
            bare = low(artifact.run(m, folder))
            m["variety"]["exceptions"] = [{"level": "C", "rule": "families", "reason": "synthetic: one writing focus this week"}]
            with_reason = artifact.run(m, folder)
            told = low(with_reason)
            if (with_reason.fail or set(bare) != set(artifact.RULES["levels"]) or not all("no teaching reason is recorded" in x for x in bare.values())
                    or "synthetic: one writing focus this week" not in told.get("C", "") or "no teaching reason is recorded" not in told.get("AB", "")):
                problems.append(f"families: without a reason {bare}; with a reason for C {told}; failures {sorted(reported(with_reason))}")
            m["variety"]["exceptions"] = [{"level": "C", "rule": "task-types", "reason": "synthetic"}]      # the minimum of exercise types has no exception
            if not any(x.startswith("MANIFEST: variety exception") for x in reported(artifact.run(m, folder))):
                problems.append("families: an exception to the minimum of exercise types was accepted")

        # A learning page without any readable text (outlined or scanned): the header cannot be recognised either
        # way, so it is handed to a person instead of being failed as missing. (Its exercises are not readable
        # either, which other checks report; only the header lines of that page matter here.)
        scanned = base / "wolf" / "learning-page-as-picture"
        if scanned.exists():
            shutil.rmtree(scanned)
        shutil.copytree(good, scanned)
        m = json.loads((scanned / "manifest.json").read_text())
        main_file = next(f for f in m["files"] if f["name"].endswith("_Worksheet.pdf"))
        n = next(i for i, p in enumerate(pages_of(m)) if p.get("kind") == "normal" and p.get("purpose") == "classwork")
        doc = artifact.fitz.open(scanned / main_file["name"])
        picture = doc[n].get_pixmap(dpi=100)
        size = doc[n].rect
        doc.delete_page(n)
        doc.new_page(pno=n, width=size.width, height=size.height).insert_image(size, pixmap=picture)
        data = doc.tobytes()
        (scanned / main_file["name"]).write_bytes(data)
        main_file["sha256"] = artifact.hashlib.sha256(data).hexdigest()
        rep = artifact.run(m, scanned)
        here = lambda rows: {x["code"] for x in rows if x["where"].endswith(f" p.{n + 1}") and x["code"].startswith("HDR-01/")}
        if here(rep.review) != {"HDR-01/header-not-readable"} or here(rep.fail):
            problems.append(f"unreadable learning page: page {n + 1} flagged {sorted(here(rep.review))}, failed {sorted(here(rep.fail))}")

        # A pilot before the merge: the run names the candidate branch, says it is not the approved main, and never
        # shows the policy source as verified. Needs a checkout whose rule files are committed, as in CI.
        git = lambda *a: subprocess.run(["git", *a], cwd=artifact.qa.ROOT, capture_output=True, text=True)      # the paths below are relative to the repository root
        head, dirty = git("rev-parse", "HEAD"), git("status", "--porcelain", "--", *artifact.qa.POLICY_PATHS, *artifact.qa.CHECKER_PATHS)
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--approved-ref", "HEAD", "--candidate-ref", "HEAD"], capture_output=True, text=True)
        if out.returncode != 2:
            problems.append("command line: --approved-ref and --candidate-ref were accepted together\n" + out.stdout[-300:] + out.stderr[-300:])
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good)], capture_output=True, text=True)
        if "BASIS  not verified" not in out.stdout or "PILOT" in out.stdout:
            problems.append("command line: a run without a branch did not say its basis is not verified\n" + out.stdout[:400])
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--candidate-ref", "HEAD"], capture_output=True, text=True)
        if (out.returncode != 1 or "BASIS  PILOT" not in out.stdout or "PILOT ON CANDIDATE RULES: NOT READY" not in out.stdout or "FAIL  SRC-01/policy-commit" not in out.stdout
                or "fetch the candidate branch first" not in out.stdout or "approved policy" in out.stdout):       # worded for a candidate, not for main
            problems.append("command line: a pilot whose manifest names an unknown commit was not refused as a pilot\n" + out.stdout[:600] + out.stderr[-300:])
        if head.returncode == 0 and dirty.returncode == 0 and not dirty.stdout.strip():
            pilot = base / "wolf" / "pilot"
            pilot.mkdir(exist_ok=True)
            m = json.loads((good / "manifest.json").read_text())
            m["policyCommit"] = head.stdout.strip()
            (pilot / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            out = subprocess.run(cli + [str(pilot / "manifest.json"), "--dir", str(good), "--candidate-ref", "HEAD", "--json", str(pilot / "report.json")], capture_output=True, text=True)
            try:
                basis = json.loads((pilot / "report.json").read_text())["basis"]
            except (OSError, ValueError, KeyError):
                basis = None
            if (out.returncode != 0 or not out.stdout.startswith("BASIS  PILOT") or "not a check against the approved main" not in out.stdout
                    or "PILOT ON CANDIDATE RULES: MEASURED CHECKS PASS" not in out.stdout or "EVIDENCE  SRC-01  automated: NOT CHECKED" not in out.stdout
                    or basis != {"kind": "candidate", "ref": "HEAD", "commit": head.stdout.strip(), "policyCommit": head.stdout.strip(), "verified": True}):
                problems.append(f"command line: pilot on the candidate commit gave basis {basis}\n" + out.stdout[:600] + out.stderr[-300:])
            # Naming another branch or commit "approved" does not make it the approved branch: the run fails its policy check.
            out = subprocess.run(cli + [str(pilot / "manifest.json"), "--dir", str(good), "--approved-ref", "HEAD"], capture_output=True, text=True)
            if (out.returncode != 1 or "FAIL  SRC-01/policy-commit" not in out.stdout or "--approved-ref takes the approved branch only" not in out.stdout
                    or "policy commit not verified" not in out.stdout or "EVIDENCE  SRC-01  automated: FAIL" not in out.stdout):
                problems.append("command line: a commit named as the approved branch was accepted as approved policy\n" + out.stdout[:600] + out.stderr[-300:])
            # The approved branch itself: here the commit of this checkout stands in for it, as the rules file would name it.
            real_refs, real_argv, said = list(artifact.RULES["approvedRefs"]), sys.argv, io.StringIO()
            artifact.RULES["approvedRefs"][:] = ["HEAD"]
            sys.argv = [cli[-1], str(pilot / "manifest.json"), "--dir", str(good), "--approved-ref", "HEAD"]
            try:
                with contextlib.redirect_stdout(said):
                    code = artifact.main()
            finally:
                artifact.RULES["approvedRefs"][:] = real_refs
                sys.argv = real_argv
            if code != 0 or not said.getvalue().startswith("BASIS  approved branch HEAD") or "PILOT" in said.getvalue() or "EVIDENCE  SRC-01  automated: PASS" not in said.getvalue():
                problems.append("command line: the same pack against the approved branch was not reported as such\n" + said.getvalue()[:600])
        else:
            print("pilot on the candidate commit: not run here, the rule files or checkers of this checkout are not committed")

        # The same homework page twice for one level is a repeated page, also when one of the two is shared with another level.
        folder = base / "wolf" / "homework-duplicate"
        m = json.loads((folder / "manifest.json").read_text())
        twice = next((x for x in artifact.run(m, folder).fail if x["code"] == "HW-01/duplicate-page"), None)
        if twice is None:
            problems.append("shared homework page: the duplicate fixture reported no duplicate")
        else:
            second, first = int(twice["where"].split(" p.")[1]), int(twice["message"].split("identical to p.")[1].split(";")[0])
            for n, label in ((first, "the first"), (second, "the second")):
                shared = json.loads(json.dumps(m))
                page = pages_of(shared)[n - 1]
                page["levels"] = [page.pop("level"), "C"]
                rep = artifact.run(shared, folder)
                if "HW-01/duplicate-page" not in reported(rep) or any(x["code"] == "LVL-01/same-page-in-two-levels" and x["where"].endswith(f" p.{second}") for x in rep.review):
                    problems.append(f"shared homework page: with {label} of two identical pages shared by two levels, got {sorted(reported(rep))}")

        # An empty content page was not measured at all: no page-level check may show PASS because of it.
        folder = base / "wolf" / "content-page-empty"
        rep = artifact.run(json.loads((folder / "manifest.json").read_text()), folder)
        shown = {e["id"]: e["automated"] for e in rep.evidence}
        if "PDF-01/empty-page" not in reported(rep) or "PASS" in shown.values():
            problems.append(f"evidence: with an empty content page the pack gave {sorted(reported(rep))} {shown}")
        # An inline picture cannot be compared with the illustration plan: the asset check is flagged, not shown as passed.
        folder = base / "wolf" / "inline-picture"
        rep = artifact.run(json.loads((folder / "manifest.json").read_text()), folder)
        shown = {e["id"]: e["automated"] for e in rep.evidence}
        if rep.fail or shown["AST-01"] != "FLAGGED" or shown["IMG-01"] != "FLAGGED":
            problems.append(f"evidence: with an inline picture the pack gave {sorted(reported(rep))} {shown}")

        # A newspaper homework page keeps the homework red, and the line a person gets says so; a classwork page has no such label.
        for n, purpose in ((hw, "homework"), (next(i for i, p in enumerate(pages_of(wolf), 1) if p.get("kind") == "normal" and p.get("purpose") == "classwork"), "classwork")):
            paper = json.loads(json.dumps(wolf))
            pages_of(paper)[n - 1]["mode"] = "newspaper"
            said = [x["message"] for x in artifact.run(paper, good).review if x["code"] == "MODE-01/non-standard-mode-on-learning-page"]
            if len(said) != 1 or ("apart from the red HOMEWORK label and title" in said[0]) != (purpose == "homework"):
                problems.append(f"newspaper {purpose} page: the review line says {said}")

        # The report file is written beside its target and put in place in one step: a write that fails
        # leaves an earlier report as it was, and the run says so with its own exit code.
        kept_report = (good / "report.json").read_bytes()
        real_replace = artifact.os.replace

        def no_room(*a, **k):
            raise OSError(28, "No space left on device")
        artifact.os.replace = no_room
        try:
            said = artifact.write_report(good / "report.json", {"synthetic": True})
        finally:
            artifact.os.replace = real_replace
        if not said or (good / "report.json").read_bytes() != kept_report or [p.name for p in good.iterdir() if p.name.endswith(".tmp")]:
            problems.append(f"report file: a failed write said {said!r} and left {sorted(p.name for p in good.iterdir() if 'report' in p.name)}")
        if artifact.write_report(good / "report-2.json", {"synthetic": True}) or json.loads((good / "report-2.json").read_text()) != {"synthetic": True}:
            problems.append("report file: a normal write did not produce the report")
        (good / "report-2.json").unlink()
        longest = good / ("r" * 250 + ".json")          # 255 bytes: the temporary file beside it must not need a longer name
        if artifact.write_report(longest, {"synthetic": True}) or json.loads(longest.read_text()) != {"synthetic": True} or [p.name for p in good.iterdir() if p.name.endswith(".tmp")]:
            problems.append("report file: a report with the longest possible file name was not written")
        longest.unlink(missing_ok=True)
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--json", str(good / "no-such-folder" / "report.json")], capture_output=True, text=True)
        if out.returncode != 2 or "REPORT NOT WRITTEN" not in out.stdout or "MEASURED CHECKS PASS" not in out.stdout or "Traceback" in out.stderr:
            problems.append("command line: a report that could not be written was not reported as such\n" + out.stdout[-400:] + out.stderr[-400:])

        # The packs take their activity IDs from the registry as it is now. Retiring an ID they usually record, or
        # its family, is a normal registry change: another active activity takes the role, and the packs stay valid.
        usual = dict(fixtures.cast())
        for gone in [*fixtures.ROLES, fixtures.BROAD, *sorted({f for _, f in usual.values()})]:
            changed = json.loads(json.dumps(fixtures.REGISTRY))
            for x in changed["detail"] + changed["family"]:
                if x["id"] == gone:
                    x["status"] = "retired"
            try:
                now = fixtures.cast(changed)
            except RuntimeError as e:
                problems.append(f"cast: with {gone} retired the packs cannot be built ({e})")
                continue
            idx = artifact.qa.Index(changed)
            tasks = [{"type": i, "family": f} for i, f in now.values()]
            if (gone in {i for i, _ in now.values()} | {f for _, f in now.values()} or not all(artifact.qa.task_family_valid(t, idx) for t in tasks)
                    or artifact.qa.distinct_families(tasks, idx) != len(now) or artifact.qa.distinct_tasks(tasks, idx) != len(now)):
                problems.append(f"cast: with {gone} retired the packs would record {now}")

        # Six roles that can be filled, though not by taking the first free activity each time: X1 would leave the last
        # role empty (X2 shares its family, X3 its name). Without X2 no choice works, and only then the cast fails.
        made = {"family": [{"id": f"F{i}"} for i in range(1, 8)],
                "detail": [{"id": r, "primaryFamily": f"F{i}", "name": f"usual {i}", "skill": "s"} for i, r in enumerate(fixtures.ROLES[:4], 1)]
                          + [{"id": "X1", "primaryFamily": "F5", "name": "Match", "skill": "a"}, {"id": "X2", "primaryFamily": "F5", "name": "Draw", "skill": "a"},
                             {"id": "X3", "primaryFamily": "F6", "name": "Match", "skill": "b"}]}
        try:
            got = fixtures.cast(made)
            if [got[r] for r in fixtures.ROLES[4:]] != [("X2", "F5"), ("X3", "F6")] or [got[r][0] for r in fixtures.ROLES[:4]] != list(fixtures.ROLES[:4]):
                problems.append(f"cast: six roles that fit were filled as {got}")
        except RuntimeError as e:
            problems.append(f"cast: six roles that fit were not found ({e})")
        try:
            got = fixtures.cast({**made, "detail": [x for x in made["detail"] if x["id"] != "X2"]})
            problems.append(f"cast: a registry in which no six activities fit was cast as {got}")
        except RuntimeError:
            pass
        # A usual ID can itself stand in the way: with it, only four other activities fit; without it, six do.
        blocked = {"family": made["family"],
                   "detail": [{"id": fixtures.ROLES[0], "primaryFamily": "F1", "name": "Match", "skill": "s"}]
                             + [{"id": f"Y{i}", "primaryFamily": f"F{i + 1}", "name": f"other {i}", "skill": "s"} for i in range(1, 5)]
                             + [{"id": "Y5", "primaryFamily": "F1", "name": "other 5", "skill": "s"}, {"id": "Y6", "primaryFamily": "F6", "name": "Match", "skill": "b"}]}
        try:
            got = fixtures.cast(blocked)
            if sorted(i for i, _ in got.values() if i.startswith("Y")) != [f"Y{i}" for i in range(1, 7)] or list(got)[:6] != list(fixtures.ROLES):
                problems.append(f"cast: with a usual ID in the way the roles were filled as {got}")
        except RuntimeError as e:
            problems.append(f"cast: with a usual ID in the way no cast was found ({e})")

        # A page that cannot be read: nothing measured on pages may be shown as PASS for the pack.
        real = artifact.fitz.Page.get_bboxlog

        def unreadable(page, *a, **k):
            if page.number == 0:
                raise RuntimeError("synthetic: page cannot be read")
            return real(page, *a, **k)
        artifact.fitz.Page.get_bboxlog = unreadable
        try:
            rep = artifact.run(wolf, good)
        finally:
            artifact.fitz.Page.get_bboxlog = real
        shown = {e["id"]: e["automated"] for e in rep.evidence}
        if "PDF-01/render" not in reported(rep) or shown["PDF-01"] != "FAIL" or "PASS" in shown.values():
            problems.append(f"evidence: with an unreadable page the pack gave {sorted(reported(rep))} {shown}")
        # A review nobody recorded keeps the pack NOT READY, and the files are measured all the same.
        open_review = json.loads(json.dumps(wolf))
        open_review["reviews"]["HWS-01"]["status"] = "NOT CHECKED"
        rep = artifact.run(open_review, good)
        shown = {e["id"]: (e["automated"], e["person"]) for e in rep.evidence}
        if [x["message"] for x in rep.fail] != ["HWS-01: status"] or shown["HWS-01"] != ("NOT CHECKED", "NOT CHECKED") or shown["PDF-01"] != ("PASS", "PASS"):
            problems.append(f"evidence: an unrecorded review gave {rep.fail} {shown}")

        # Level schemes: an A–F pack beside a legacy pack. Nothing is matched across the schemes, and it is said so.
        six_dir = base / "wolf" / "af"
        six = json.loads((six_dir / "manifest.json").read_text())
        rep = artifact.run(six, six_dir, previous=[wolf])
        lines = [(x["code"], x["where"], x["message"]) for x in rep.review]
        if rep.fail or [c for c, _, _ in lines] != ["VAR-01/previous-pack-not-comparable"] or "levels are not translated between schemes" not in lines[0][2] \
                or not any("uses the level scheme abcde-v1" in i for i in rep.info):
            problems.append(f"level schemes · a legacy pack before an A–F pack: failures {reported(rep)}, flags {lines}")
        rep = artifact.run(wolf, good, previous=[six])
        lines = [(x["code"], x["message"]) for x in rep.review]
        if rep.fail or [c for c, _ in lines] != ["VAR-01/previous-pack-not-comparable"]:
            problems.append(f"level schemes · an A–F pack before a legacy pack: failures {reported(rep)}, flags {lines}")
        # Within one scheme the comparison works as before: the same A–F pack again repeats its plan, level by level,
        # and a word recorded with unknown history that an earlier pack of the scheme has is handed to a person.
        rep = artifact.run(six, six_dir, previous=[six])
        where = sorted(x["where"] for x in rep.review if x["code"] == "VAR-01/repeats-previous-pack")
        if rep.fail or where != list("ABCDEF"):
            problems.append(f"level schemes · the same A–F pack as its earlier pack: failures {reported(rep)}, repeats reported for {where}")
        unsure = json.loads(json.dumps(six))
        for t in unsure["vocabularyPlan"]["levels"]["B"]["targets"][1:3]:
            t["status"] = "unknown"
        told = [x["message"] for x in artifact.run(unsure, six_dir, previous=[six]).review if x["code"] == "VOC-01/recorded-new-but-in-earlier-pack" and x["where"] == "B"]
        if sum("is recorded as unknown" in x for x in told) != 2:
            problems.append(f"level schemes · unknown history beside an earlier pack with the same sense: {told}")
        info = [i for i in artifact.run(unsure, six_dir).info if i.startswith("vocabulary plan · B")]
        if not info or "2 with unknown history" not in info[0]:
            problems.append(f"level schemes · the summary does not count unknown history: {info}")
        if any(i.startswith("study layout · not decided") for i in artifact.run(six, six_dir).info):
            problems.append("level schemes · the A–F report says the study layout of a level was not measured; every A–F level has one")

        # Earlier packs: repeating a plan or changing a text role is handed to a person, never failed.
        earlier = json.loads((base / "float" / "clean" / "manifest.json").read_text())
        other = json.loads(json.dumps(earlier))
        for d in other["levels"].values():
            d["tasks"].pop()                                        # a different set of exercise types and families
        next(t for t in other["styleTokens"] if t["role"] == "title")["size"] = 26
        families_only = json.loads(json.dumps(earlier))
        for d in families_only["levels"].values():                  # another activity of the same family, when the registry has one
            next(t for t in d["tasks"] if t["type"] == fixtures.CAST["WRT-02"][0])["type"] = (fixtures.SIBLING or fixtures.CAST["WRT-02"])[0]
        for label, previous, expect, absent, phrase in (
                ("same plan", [earlier], "VAR-01/repeats-previous-pack", "TPL-01/token-changed", "same exercise types"),
                *([("same families", [families_only], "VAR-01/repeats-previous-pack", "TPL-01/token-changed", "same Worksheet(HM) families")] if fixtures.SIBLING else []),
                ("other plan, other title size", [other], "TPL-01/token-changed", "VAR-01/repeats-previous-pack", "26 pt")):
            rep = artifact.run(wolf, good, previous=previous)
            lines = {x["code"]: x["message"] for x in rep.review}
            if rep.fail or expect not in lines or absent in lines or phrase not in lines[expect]:
                problems.append(f"earlier packs · {label}: failures {reported(rep)}, flags {lines}")
        # The vocabulary plan against earlier packs (Core §4.1): the record is compared, never the difficulty.
        taught = json.loads(json.dumps(wolf))                       # an earlier pack with the same targets at every level
        other_sense = json.loads(json.dumps(wolf))                  # the same id, standing for another lemma and sense there
        moved = other_sense["vocabularyPlan"]["levels"]["AB"]["targets"][1]["id"]
        for d in other_sense["vocabularyPlan"]["levels"].values():   # in every level, or the earlier plan would contradict itself
            for t in d["targets"]:
                if t["id"] == moved:
                    t.update(lemma="other", sense="another synthetic sense")
        unplanned = json.loads(json.dumps(wolf))
        del unplanned["vocabularyPlan"]
        across = {"VOC-01/recorded-new-but-in-earlier-pack", "VOC-01/target-id-means-something-else"}
        for label, previous, expect, phrase in (
                ("same targets", [taught], "VOC-01/recorded-new-but-in-earlier-pack", "recorded as new"),
                ("an id with another sense", [other_sense], "VOC-01/target-id-means-something-else", "an id keeps one lemma and sense")):
            rep = artifact.run(wolf, good, previous=previous)
            lines = {x["code"]: x["message"] for x in rep.review}
            if rep.fail or expect not in lines or phrase not in lines[expect] or not any(x.startswith("vocabulary mix · AB · ") for x in rep.info):
                problems.append(f"vocabulary across packs · {label}: failures {reported(rep)}, flags {lines}")
        review_words = {x["message"].split("”")[0].lstrip("“") for x in artifact.run(wolf, good, previous=[taught]).review if x["code"] == "VOC-01/recorded-new-but-in-earlier-pack"}
        if wolf["vocabularyPlan"]["levels"]["AB"]["targets"][0]["word"] in review_words:
            problems.append(f"vocabulary across packs: a target recorded as review was flagged as new: {sorted(review_words)}")
        for label, this, previous, note in (
                ("an earlier pack without a plan", wolf, [unplanned], "records no usable plan"),
                ("an earlier pack with other words", wolf, [earlier], "vocabulary mix · AB · "),
                ("this pack without a plan", unplanned, [taught], "vocabulary plan · not recorded")):
            rep = artifact.run(this, good, previous=previous)
            if rep.fail or across & {x["code"] for x in rep.review} or not any(note in x for x in rep.info):
                problems.append(f"vocabulary across packs · {label}: failures {reported(rep)}, flags {sorted(x['code'] for x in rep.review)}")
        # What the plan records is printed for the reviewer; a measured PASS under the picture checks is never artwork approval.
        rep = artifact.run(wolf, good)
        if not any(x.startswith("vocabulary plan · AB · Core 4 / Topic 2 / Challenge 0 (planning default Core 4 / Topic 2 / Challenge 0) · 5 new, 1 review") for x in rep.info) \
                or not any(x.startswith("artwork · ") and "says nothing about illustration quality" in x for x in rep.info):
            problems.append(f"vocabulary plan: the summary or the artwork note is missing: {rep.info}")
        # A pack that owes the plan and has none: the three calibration reviews read NOT CHECKED whatever the manifest claims,
        # and the files are measured all the same.
        owed = base / "wolf" / "plan-missing-when-required"
        rep = artifact.run(json.loads((owed / "manifest.json").read_text()), owed)
        shown = {e["id"]: (e["automated"], e["person"]) for e in rep.evidence}
        calibration = set(artifact.RULES["vocabularyPlan"]["calibrationReviewIds"])
        if len(rep.fail) != 1 or {k for k, v in shown.items() if v[1] == "NOT CHECKED"} != calibration or shown["PDF-01"] != ("PASS", "PASS"):
            problems.append(f"vocabulary plan owed and missing: {rep.fail} {shown}")
        # A faulty plan supports nothing either, in a pack of any date.
        broken = base / "wolf" / "plan-rationale-missing"
        rep = artifact.run(json.loads((broken / "manifest.json").read_text()), broken)
        if {e["id"] for e in rep.evidence if e["person"] == "NOT CHECKED"} != calibration:
            problems.append(f"faulty vocabulary plan: evidence {[(e['id'], e['person']) for e in rep.evidence]}")
        failed = json.loads((broken / "manifest.json").read_text())      # what a person recorded as failed is never softened
        failed["reviews"]["LVL-01"]["status"] = "FAIL"
        shown = {e["id"]: e["person"] for e in artifact.run(failed, broken).evidence}
        if shown["LVL-01"] != "FAIL" or shown["VOC-01"] != "NOT CHECKED":
            problems.append(f"faulty vocabulary plan: a recorded FAIL was shown as {shown['LVL-01']}")
        # The manifest check alone prints the same lines for a person.
        mixed = base / "wolf" / "plan-mix-reason-recorded" / "manifest.json"
        out = subprocess.run([sys.executable, str(HERE / "worksheet-qa.py"), str(mixed)], capture_output=True, text=True)
        if out.returncode != 0 or "REVIEW  VOC-01/mix-differs-from-planning-default  AB: " not in out.stdout or "reason in the plan: synthetic" not in out.stdout:
            problems.append("manifest check: another mix with its reason was not printed for a person\n" + out.stdout[-600:] + out.stderr[-300:])
        # The template line says PASS only after the pack's text roles were compared with the measured template in the
        # rules file. Agreeing with an earlier pack is never that: both can share the same wrong size. While the token
        # table is proposed there is no template to compare with. And an empty file is not an earlier pack.
        status = artifact.RULES["templateTokens"]
        was = dict(status)
        same = json.loads(json.dumps(fixtures.TOKENS))
        bigger = [dict(t, size=t["size"] + 1) if t["role"] == "body" else t for t in same]
        fewer = [t for t in same if t["role"] != "body"]
        more = same + [{"role": "caption", "font": "NimbusSans-Regular", "size": 9, "color": "#000000"}]
        for state, tokens, label, previous, want, code in (
                ("measured", same, "template matches", None, "PASS", None),
                ("measured", same, "template matches, earlier pack too", [earlier], "PASS", None),
                ("measured", bigger, "template has another body size, earlier pack agrees with this one", [earlier], "FLAGGED", "TPL-01/token-differs-from-template"),
                ("measured", fewer, "a role the template does not have", None, "FLAGGED", "TPL-01/role-not-in-template"),
                ("measured", more, "a role of the template the pack does not declare", None, "FLAGGED", "TPL-01/template-role-not-declared"),
                ("measured", same, "template matches, earlier pack differs", [other], "FLAGGED", "TPL-01/token-changed"),
                ("proposed", None, "same roles, tokens not measured", [earlier], "NOT CHECKED", None),
                ("proposed", None, "changed role, tokens not measured", [other], "FLAGGED", "TPL-01/token-changed"),
                ("proposed", None, "empty file", [{}], "NOT CHECKED", None)):
            status.clear()
            status.update({"status": state, **({"tokens": tokens} if tokens else {})})
            try:
                rep = artifact.run(wolf, good, previous=previous)
            finally:
                status.clear()
                status.update(was)
            if (state == "proposed") != any(x.startswith("template · the style-token table is proposed") for x in rep.info):
                problems.append(f"template · {label}: the run does not say whether the token table is measured")
            got = next(e["automated"] for e in rep.evidence if e["id"] == "TPL-01")
            said = {x["code"] for x in rep.review if x["code"].startswith("TPL-01/")}
            empty = "VAR-01/previous-pack-not-comparable" in {x["code"] for x in rep.review}
            compared = not previous or any("compared with %d manifest(s)" % (0 if empty else 1) in x for x in rep.info)
            if rep.fail or got != want or said != ({code} if code else set()) or empty != (label == "empty file") or not compared:
                problems.append(f"template · {label}: evidence {got}, expected {want}; template flags {sorted(said)}; failures {reported(rep)}")
        # An earlier manifest with exercises for some levels only: those levels are compared, the others are named.
        partial = json.loads(json.dumps(earlier))
        partial["levels"]["C"]["tasks"] = []
        rep = artifact.run(wolf, good, previous=[partial])
        gaps = [x["where"] for x in rep.review if x["code"] == "VAR-01/previous-pack-not-comparable"]
        repeats = {x["where"] for x in rep.review if x["code"] == "VAR-01/repeats-previous-pack"}
        if rep.fail or len(gaps) != 1 or not gaps[0].endswith("· C") or repeats != {"AB", "DE"}:
            problems.append(f"earlier packs · one level empty: not comparable at {gaps}, repeats at {sorted(repeats)}, failures {reported(rep)}")
        # Exercises recorded without their family: the types are still compared, the missing family comparison is named.
        # Built from the earlier pack itself, not from a sibling activity the registry may not have: one exercise
        # less in C makes its types differ, and the exercises that remain carry no family.
        bare = json.loads(json.dumps(earlier))
        bare["levels"]["C"]["tasks"].pop()
        for t in bare["levels"]["C"]["tasks"]:
            del t["family"]
        rep = artifact.run(wolf, good, previous=[bare])
        gaps = [x["where"] for x in rep.review if x["code"] == "VAR-01/previous-pack-not-comparable"]
        repeats = {x["where"] for x in rep.review if x["code"] == "VAR-01/repeats-previous-pack"}
        if rep.fail or len(gaps) != 1 or not gaps[0].endswith("· C") or repeats != {"AB", "DE"}:
            problems.append(f"earlier packs · families missing in one level: not comparable at {gaps}, repeats at {sorted(repeats)}, failures {reported(rep)}")
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--previous", str(base / "float" / "clean" / "manifest.json")], capture_output=True, text=True)
        if out.returncode != 0 or "REVIEW  VAR-01/repeats-previous-pack" not in out.stdout or "EVIDENCE  HWS-01  automated: NOT CHECKED  ·  person: PASS" not in out.stdout:
            problems.append("command line: --previous did not flag a repeated plan\n" + out.stdout[-900:] + out.stderr[-600:])

        kept = (base / "float" / "clean" / "manifest.json").read_bytes()       # the report must not replace an earlier manifest either
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good), "--previous", str(base / "float" / "clean" / "manifest.json"),
                                    "--json", str(base / "float" / "clean" / "manifest.json")], capture_output=True, text=True)
        if out.returncode != 2 or (base / "float" / "clean" / "manifest.json").read_bytes() != kept:
            problems.append("command line: --json pointed at an earlier manifest was not refused\n" + out.stdout[-600:] + out.stderr[-600:])

        # --measure reads a template back out of a PDF: for a clean pack that is exactly the declared tokens.
        out = subprocess.run(cli + ["--measure", str(good / wolf["files"][0]["name"])], capture_output=True, text=True)
        try:
            found = json.loads(out.stdout)
            measured = {(t["font"], t["size"], t["color"]) for t in found["proposedStyleTokens"]}
            declared = {(t["font"], float(t["size"]), t["color"]) for t in fixtures.TOKENS}
            if out.returncode != 0 or measured != declared or found["pages"] != wolf["files"][0]["pages"] or any(t["role"] for t in found["proposedStyleTokens"]):
                problems.append(f"--measure: read {sorted(measured)}, the pack declares {sorted(declared)}")
        except (ValueError, KeyError) as e:
            problems.append(f"--measure: no usable output ({type(e).__name__})\n" + out.stdout[-600:] + out.stderr[-600:])
        # A page saved turned measures like the same page saved upright: header band, margins, picture sizes.
        sides = []
        turned_doc = artifact.fitz.open(base / "wolf" / "vocabulary-page-saved-turned" / wolf["files"][0]["name"])
        n = next((i for i, pg in enumerate(turned_doc) if pg.rotation), None)
        if n is None:
            problems.append("--measure: the turned variant has no turned page")
        for variant in ("clean", "vocabulary-page-saved-turned") if n is not None else ():
            folder = base / "wolf" / variant
            doc = artifact.fitz.open(folder / wolf["files"][0]["name"])
            doc.select([n])                     # the same page of both packs, alone in a file
            doc.save(folder / "one-page.pdf")
            sides.append((n, artifact.measure(folder / "one-page.pdf")))
            (folder / "one-page.pdf").unlink()
        if len(sides) == 2:
            def near(a, b):
                if isinstance(a, dict) and isinstance(b, dict):
                    return a.keys() == b.keys() and all(near(a[k], b[k]) for k in a)
                if isinstance(a, list) and isinstance(b, list):
                    return len(a) == len(b) and all(near(x, y) for x, y in zip(a, b))
                if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                    return abs(a - b) <= 1
                return a == b
            keys = ("pageSizesPt", "smallestMarginsPt", "pictureSizesPt", "firstPageHeaderBand")
            upright, turned = ({k: m[k] for k in keys} for _, m in sides)
            if not upright["firstPageHeaderBand"] or not near(upright, turned):
                problems.append(f"--measure: a turned page measured differently\n  upright {upright}\n  turned  {turned}")
        broken = base / "wolf" / "not-a-pdf"
        out = subprocess.run(cli + ["--measure", str(next(broken.glob("*.pdf")))], capture_output=True, text=True)
        if out.returncode != 1 or "CANNOT MEASURE" not in out.stdout:
            problems.append("--measure: a file that is not a PDF was not refused\n" + out.stdout[-600:] + out.stderr[-600:])
        # ---- complete pack: what the report says, and what a lifecycle status may claim ----
        whole = base / "restaurant" / "cp"
        pack = json.loads((whole / "manifest.json").read_text())
        out = subprocess.run(cli + [str(whole / "manifest.json"), "--dir", str(whole), "--json", str(whole / "report.json")], capture_output=True, text=True)
        try:
            written = json.loads((whole / "report.json").read_text()).get("contract", "")
        except (OSError, ValueError):
            written = ""
        if (out.returncode != 0 or "INFO  contract · complete pack (schemaVersion 2)" not in out.stdout or "TEACHER ONLY" not in out.stdout
                or "student print range" not in out.stdout or "complete pack" not in written):
            problems.append("complete pack: the command line did not report the contract and the audience of each print range\n" + out.stdout[:900] + out.stderr[-300:])
        out = subprocess.run(cli + [str(good / "manifest.json"), "--dir", str(good)], capture_output=True, text=True)
        if "INFO  contract · legacy split pack (schemaVersion 1): this result cannot certify a complete-pack export" not in out.stdout:
            problems.append("complete pack: a split-pack result did not say that it cannot certify a complete-pack export\n" + out.stdout[:600])
        shown = {e["id"]: (e["automated"], e["person"]) for e in artifact.run(pack, whole).evidence}
        if shown["PDF-02"] != ("PASS", "PASS") or shown["HDR-01"][0] != "FLAGGED" or shown["ACT-01"][0] != "NOT CHECKED" or shown["VOC-03"][0] != "PASS":
            problems.append(f"complete pack: evidence of the clean pack gave {shown}")
        # Verified is a claim about this exact file under the approved rules. With a measured template the manifest
        # can carry the status; the run still refuses it when it was not checked against the approved branch, or
        # when anything in the same run failed.
        claimed = base / "restaurant" / "cp-verified-with-evidence"
        verified = json.loads((claimed / "manifest.json").read_text())
        status = artifact.RULES["templateTokens"]
        was = dict(status)
        status.update(status="measured", tokens=json.loads(json.dumps(fixtures.TOKENS)))
        try:
            def refusal(m, **basis):
                rep = artifact.run(m, claimed, **basis)
                return reported(rep), next((x["message"] for x in rep.fail if x["code"] == "PDF-02/lifecycle-status-not-supported"), "")
            fails, why = refusal(verified)
            if fails != {"PDF-02/lifecycle-status-not-supported"} or "approved branch" not in why or "failure(s)" in why:
                problems.append(f"lifecycle: a Verified pack measured without the approved branch gave {sorted(fails)}: {why}")
            other = json.loads(json.dumps(verified))
            other["topic"] = "Another Topic"
            fails, why = refusal(other)
            if "HDR-01/topic-missing" not in fails or "failure(s) in this run" not in why:
                problems.append(f"lifecycle: a Verified pack with a failing page gave {sorted(fails)}: {why}")
            if head.returncode == 0 and dirty.returncode == 0 and not dirty.stdout.strip():
                verified["policyCommit"] = head.stdout.strip()
                fails, why = refusal(verified, candidate_ref="HEAD")
                if fails != {"PDF-02/lifecycle-status-not-supported"} or "approved branch" not in why:
                    problems.append(f"lifecycle: a Verified pack on a candidate branch gave {sorted(fails)}: {why}")
                fails, why = refusal(verified, approved_ref="HEAD")         # a commit named as approved is not the approved branch
                if fails != {"SRC-01/policy-commit", "PDF-02/lifecycle-status-not-supported"} or "approved branch" not in why:
                    problems.append(f"lifecycle: a Verified pack measured against a commit named as approved gave {sorted(fails)}: {why}")
                real_refs = list(artifact.RULES["approvedRefs"])
                artifact.RULES["approvedRefs"][:] = ["HEAD"]                # here the commit of this checkout stands in for the approved branch
                try:
                    fails, why = refusal(verified, approved_ref="HEAD")
                finally:
                    artifact.RULES["approvedRefs"][:] = real_refs
                if fails:
                    problems.append(f"lifecycle: a Verified pack with evidence, a measured template and the approved branch still failed: {sorted(fails)}")
            # Publication_Ready also needs the rights of its distribution scope cleared.
            ready = json.loads((base / "restaurant" / "cp-publication-without-rights" / "manifest.json").read_text())
            if "lifecycle: Publication_Ready needs cleared rights for its distribution scope" not in artifact.qa.validate(ready):
                problems.append("lifecycle: Publication_Ready without cleared rights passed the manifest rules with a measured template")
            ready["pack"]["rights"]["freePublic"] = "cleared"
            if [e for e in artifact.qa.validate(ready) if e.startswith("lifecycle")]:
                problems.append(f"lifecycle: Publication_Ready with evidence and cleared rights was refused: {artifact.qa.validate(ready)}")
        finally:
            status.clear()
            status.update(was)
        faulty = sum(1 for j in jobs if j[2] and j[2] not in MUST_PASS)
        print(f"{faulty - missed} of {faulty} faulty packs gave the expected result "
              f"({len(FAULTS)} kinds of fault must fail with a named code, {len(FLAGS)} warning signs must be flagged without failing; {len(fixtures.UNITS)} units)")
        print(f"of these, the complete pack (schemaVersion 2): {len(CP_FAULTS)} kinds of fault, {len(CP_FLAGS)} warning signs, built on {', '.join(sorted(CP_ONLY))}; "
              f"the clean complete pack on every unit")
        print(f"of these, the A–F level scheme (af-v1): {len(AF_FAULTS) - 1} kinds of fault, {len(AF_FLAGS)} warning sign, built on wolf; the clean A–F pack on every unit; "
              f"{len(AF_MUST_PASS) - 1} variants that must pass (history recorded as unknown; one prop shared by all bands; ten pages at one level with the reason recorded; a role label on a teacher page)")
        print(f"{len(MUST_PASS) - len(CP_MUST_PASS) - len(AF_MUST_PASS)} variant(s) of the split pack that must pass like the clean pack (Korean text in an embedded font; a page saved turned; "
              f"Name and Date with a drawn rule, on every unit; no vocabulary plan in a pack dated before it is owed; a plan in the first week it is owed; "
              f"a role label in the Teacher Guide file of a split pack), "
              f"{len(CP_MUST_PASS) - 1} of the complete pack (language and thinking targets that differ; "
              f"age and grade not assessed; age and grade recorded with evidence; a card sheet twice in one print segment; a topic word in a study slot of a standalone pack)")
        if problems:
            print("\n".join(problems))
            return 1
        print("Synthetic packs only: no real worksheet was checked.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
