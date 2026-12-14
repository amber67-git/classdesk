"""Regression test for worksheet-artifact-qa.py on synthetic packs.

    python .github/scripts/worksheet-artifact-qa.test.py [--keep FOLDER]

Builds three clean packs (Wolf, Float or Sink, At the Restaurant) that must pass, then rebuilds
each with one deliberate fault at a time. A fault counts as caught only when the checker reports
the expected code, so a pack that fails for some unrelated reason does not hide a blind check.
"""
import importlib.util
import json
import multiprocessing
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
    "vocabulary-word-above-picture": "VOC-01/study-layout",
    "vocabulary-picture-right": "VOC-01/study-layout",
    "vocabulary-picture-size-varies": "VOC-01/study-layout",
    "color-on-standard-page": "MODE-01/color-on-standard-page",
    "extra-asset-missing": "AST-01/asset-missing",
    "extra-asset-not-placed": "AST-01/asset-not-placed",
}
ONLY = {"menu-split": {"restaurant"}, "homework-task-in-other-file": {"restaurant"}}
# Warning signs: the pack must NOT fail, and the named line must be handed to a person.
FLAGS = {
    "picture-low-resolution": "IMG-01/low-ppi",
    "same-page-two-levels": "LVL-01/same-page-in-two-levels",
    "text-near-edge": "TYPO-01/text-near-edge",
    "exception-recorded": "HW-02/homework-label-color",
    "name-date-missing": "HDR-01/name-date-missing",
    "undeclared-picture": "AST-01/undeclared-picture",
    "five-families": "VAR-01/below-family-target",
    "same-name-pair": "VAR-01/same-name-two-skills",
}
# Variants that are not faults: the pack must come out exactly like the clean pack.
MUST_PASS = ["korean-meaning-lines"]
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
    if fault in MUST_PASS:
        return [f"{unit} · {fault}: {x['code']} {x['where']}: {x['message']}" for x in rep.fail] + (
            [] if flags == CLEAN_FLAGS[unit] else [f"{unit} · {fault}: flagged {sorted(flags)}, expected {sorted(CLEAN_FLAGS[unit])}"])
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

        # Evidence: every check gets one line with what the files showed and what a person recorded.
        wolf = json.loads((good / "manifest.json").read_text())
        shown = {e["id"]: (e["automated"], e["person"]) for e in artifact.run(wolf, good).evidence}
        if list(shown) != artifact.RULES["requiredReviewIds"] or shown["HDR-01"] != ("PASS", "PASS") or shown["HWS-01"] != ("NOT CHECKED", "PASS"):
            problems.append(f"evidence: clean pack gave {shown}")
        # A review nobody recorded keeps the pack NOT READY, and the files are measured all the same.
        open_review = json.loads(json.dumps(wolf))
        open_review["reviews"]["HWS-01"]["status"] = "NOT CHECKED"
        rep = artifact.run(open_review, good)
        shown = {e["id"]: (e["automated"], e["person"]) for e in rep.evidence}
        if [x["message"] for x in rep.fail] != ["HWS-01: status"] or shown["HWS-01"] != ("NOT CHECKED", "NOT CHECKED") or shown["PDF-01"] != ("PASS", "PASS"):
            problems.append(f"evidence: an unrecorded review gave {rep.fail} {shown}")

        # Earlier packs: repeating a plan or changing a text role is handed to a person, never failed.
        earlier = json.loads((base / "float" / "clean" / "manifest.json").read_text())
        other = json.loads(json.dumps(earlier))
        for d in other["levels"].values():
            d["tasks"].pop()                                        # a different set of exercise types and families
        next(t for t in other["styleTokens"] if t["role"] == "title")["size"] = 26
        families_only = json.loads(json.dumps(earlier))
        for d in families_only["levels"].values():
            next(t for t in d["tasks"] if t["type"] == "WRT-02")["type"] = "GRM-07"       # another activity of the same family
        for label, previous, expect, absent, phrase in (
                ("same plan", [earlier], "VAR-01/repeats-previous-pack", "TPL-01/token-changed", "same exercise types"),
                ("same families", [families_only], "VAR-01/repeats-previous-pack", "TPL-01/token-changed", "same Worksheet(HM) families"),
                ("other plan, other title size", [other], "TPL-01/token-changed", "VAR-01/repeats-previous-pack", "26 pt")):
            rep = artifact.run(wolf, good, previous=previous)
            lines = {x["code"]: x["message"] for x in rep.review}
            if rep.fail or expect not in lines or absent in lines or phrase not in lines[expect]:
                problems.append(f"earlier packs · {label}: failures {reported(rep)}, flags {lines}")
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
        broken = base / "wolf" / "not-a-pdf"
        out = subprocess.run(cli + ["--measure", str(next(broken.glob("*.pdf")))], capture_output=True, text=True)
        if out.returncode != 1 or "CANNOT MEASURE" not in out.stdout:
            problems.append("--measure: a file that is not a PDF was not refused\n" + out.stdout[-600:] + out.stderr[-600:])
        faulty = len(jobs) - len(fixtures.UNITS) * (1 + len(MUST_PASS))
        print(f"{faulty - missed} of {faulty} faulty packs gave the expected result "
              f"({len(FAULTS)} kinds of fault must fail with a named code, {len(FLAGS)} warning signs must be flagged without failing; {len(fixtures.UNITS)} units)")
        print(f"{len(MUST_PASS)} variant(s) that must pass like the clean pack (Korean text in an embedded font), checked on every unit")
        if problems:
            print("\n".join(problems))
            return 1
        print("Synthetic packs only: no real worksheet was checked.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
