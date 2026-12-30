#!/usr/bin/env python3
"""Build a synthetic six-level pack, take it through every gate, then repeat the failures of earlier packs one by one.

Nothing here is teaching material: words, pictures and pages are generated. The reviewer is simulated by reading the
codes as they are drawn, which is what opening the cards gives a real one. Two things are not the real ones here:
the policy commit check (a work tree is not a commit) and, without PyMuPDF, worksheet-artifact-qa.py.
"""
import copy
import ctypes
import importlib.util
import json
import multiprocessing
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("production_gate", HERE / "production-gate.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
spec = importlib.util.spec_from_file_location("production_step", HERE / "production-step.py")
step = importlib.util.module_from_spec(spec)
spec.loader.exec_module(step)
step.gate = gate
qa = gate.qa
AF = qa.SCHEMES["af-v1"]
LEVELS = list(AF["levels"])
COMMIT = subprocess.run(["git", "rev-parse", "HEAD"], cwd=gate.ROOT, capture_output=True, text=True).stdout.strip()
REAL_POLICY_CHECK = qa.policy_commit_errors
qa.policy_commit_errors = lambda *a, **k: []
gate.REVIEW["sealRounds"] = 5               # the strength of the seal is not what is tested here
CODES = []
real_code = gate.new_code


def spy_code():
    CODES.append(real_code())
    return CODES[-1]


gate.new_code = spy_code

# Rendering is the slow part, and most packs below share a PDF: keep each opened file by its content.
RealPdf, OPENED = gate.Pdf, {}


def cached_pdf(path):
    key = gate.digest(Path(path).read_bytes())
    if key not in OPENED:
        OPENED[key] = RealPdf(path)
    return OPENED[key]


gate.Pdf = cached_pdf
NOUNS = ("clock bell star candle cake balloon gift hat drum kite lantern calendar pencil bicycle guitar garden library river bridge mountain "
         "camera letter window basket blanket ladder rocket planet harbor island orchard puddle ribbon saddle teapot umbrella violin wagon "
         "compass feather journal kettle marble needle pillow quilt sailboat tunnel village whistle").split()


def drawing(path, seed, size=(660, 620)):
    """A many-coloured drawing with clear margins: no icon, and unlike every other seed."""
    rnd = random.Random(f"drawing {seed}")
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = size
    shade = lambda: tuple(rnd.randrange(20, 236) for _ in range(3)) + (255,)
    d.rounded_rectangle((w * .1, h * .1, w * .9, h * .9), 60, fill=shade())
    for _ in range(9):
        x, y, r = rnd.uniform(.2, .8) * w, rnd.uniform(.2, .8) * h, rnd.uniform(.06, .09) * w
        for ring in range(6):
            d.ellipse((x - r + ring * 6, y - r + ring * 6, x + r - ring * 6, y + r - ring * 6), fill=shade())
    for _ in range(14):
        d.line([(rnd.uniform(.15, .85) * w, rnd.uniform(.15, .85) * h) for _ in range(3)], fill=shade(), width=7)
    im.save(path)


class Writer:
    """A small PDF writer on pypdfium2, so that this test needs no second PDF library."""

    def __init__(self):
        self.doc = pdfium.PdfDocument.new()
        data = ImageFont.load_default(20).path.getvalue()
        self.buffer = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
        self.font = raw.FPDFText_LoadFont(self.doc.raw, self.buffer, len(data), raw.FPDF_FONT_TRUETYPE, 1)

    def page(self, size=(595.28, 841.89)):
        self.now = self.doc.new_page(*size)

    def text(self, s, x, y, size=13, font=None):
        o = raw.FPDFPageObj_CreateTextObj(self.doc.raw, font or self.font, size)
        raw.FPDFText_SetText(o, ctypes.cast(ctypes.create_string_buffer((s + "\0").encode("utf-16-le")), raw.FPDF_WIDESTRING))
        raw.FPDFPageObj_Transform(o, 1, 0, 0, 1, x, y)
        raw.FPDFPage_InsertObject(self.now.raw, o)

    def image(self, im, x, y, w, h):
        o = pdfium.PdfImage.new(self.doc)
        o.set_bitmap(pdfium.PdfBitmap.from_pil(im))
        o.set_matrix(pdfium.PdfMatrix().scale(w, h).translate(x, y))
        self.now.insert_obj(o)

    def cover(self, x, y, w, h):
        self.image(Image.new("RGB", (8, 8), "white"), x, y, w, h)

    def done(self):
        self.now.gen_content()

    def save(self, path):
        self.doc.save(str(path))


STUDY = "The lantern lights the path at night."


def framed(w, h):
    """An empty box to write in."""
    im = Image.new("RGB", (w * 2, h * 2), "white")
    ImageDraw.Draw(im).rectangle((0, 0, w * 2 - 1, h * 2 - 1), outline="black", width=5)
    return im


def load(folder, name):
    return json.loads((folder / name).read_text(encoding="utf-8"))


def edit(folder, name, change):
    data = load(folder, name)
    change(data)
    (folder / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


# ---- the synthetic pack, stage by stage ------------------------------------------------------------------------------

def start(folder):
    gate.init(folder, "2026_12_W05_Synthetic_New_Year", 1, LEVELS)
    drawing(folder / "art/reference/approved.png", "reference")
    read = {n: gate.digest(subprocess.run(["git", "show", f"{COMMIT}:{n}"], cwd=gate.ROOT, capture_output=True).stdout) for n in gate.RULES["policyFiles"]}

    def job(j):
        j["policy"].update(commit=COMMIT, files=read)
        j["request"] = {"intent": "EXECUTE", "quote": "Make the pack.", "source": "synthetic"}
        j["references"] = [{"id": "REF-1", "file": "art/reference/approved.png", "access": "opened"}]
        j["decisions"] = [{"id": "D-1", "intent": "EXECUTE", "status": "approved", "by": "owner", "quote": "Two extra pages for F.", "source": "synthetic"},
                          {"id": "D-2", "intent": "PROPOSE", "status": "proposed", "what": "another border"}]
    edit(folder, "job.json", job)
    edit(folder, "sources.json", lambda s: s.update(sources=[
        {"id": "SRC-own", "origin": "original", "use": "content", "commercialUse": "cleared", "license": "own work", "evidence": "made for this test", "access": "opened"},
        {"id": "SRC-art", "origin": "ai-generated", "use": "content", "commercialUse": "cleared", "license": "terms of the generator", "evidence": "read for this test", "access": "opened"},
        {"id": "SRC-book", "origin": "third-party", "use": "reading-resource", "commercialUse": "unknown", "access": "opened", "reproduced": False},
        {"id": "SRC-font", "origin": "third-party", "use": "font", "commercialUse": "cleared", "license": "open font", "evidence": "license file", "access": "opened"},
        {"id": "SRC-sheet", "origin": "third-party", "use": "content", "commercialUse": "incompatible", "status": "excluded", "replacedBy": "SRC-own"}]))
    names, levels, pages, assets = iter(NOUNS), {}, [], []
    for level in LEVELS:
        words = []
        for role, n in AF["planningMix"][level].items():
            for _ in range(n):
                word = next(names)
                words.append({"word": word, "role": role, "sense": f"the thing called {word}", "pos": "noun", "definition": f"A {word} is a thing you can see.",
                              "source": "SRC-own", "asset": f"AS-{word}"})
                assets.append({"id": f"AS-{word}", "meaning": word, "depicts": f"one whole {word} on its own", "source": "SRC-art", "file": f"art/files/{word}.png"})
        levels[level] = {"words": words}
        total = AF["studentPages"] + (2 if level == "F" else 0)
        for i in range(total):
            kind = "vocabulary" if i == 0 or (i == 1 and len(words) > 10) else "homework" if i >= total - 2 else "reading" if i == 2 else "classwork"
            part = words[:6] if len(words) > 10 and i == 0 else words[6:] if len(words) > 10 and i == 1 else words if i == 0 else [words[i % len(words)]]
            page = {"id": f"{level}{i + 1}", "level": level, "kind": kind, "title": f"Level {level} page {i + 1}", "illustrations": [w["asset"] for w in part]}
            if kind in ("classwork", "homework"):
                page["workedExample"] = f"Example: I see a {part[0]['word']}."
            if kind != "vocabulary":
                pool = AF["activityTypes"]["homework" if kind == "homework" else "classwork"][level]
                page.update(writing=gate.FIT["mostWriting"][level], writingLines=3 if level == "A" else 4, activity=pool[i % len(pool)])
            if level == "F" and i in (3, 4):
                page["extensionUse"] = "reasoning"
            pages.append(page)
    edit(folder, "plan/vocabulary.json", lambda v: v.update(levels=levels))
    edit(folder, "plan/pages.json", lambda v: v.update(pages=pages, extensions={"F": "Two reasoning pages before the long writing task."}))
    edit(folder, "art/inventory.json", lambda v: v.update(assets=assets))


def draw_all(folder):
    for a in load(folder, "art/inventory.json")["assets"]:
        drawing(folder / a["file"], a["id"])


def student_page(w, folder, page, assets, fault=None):
    w.page((612, 792) if fault == "letter" else (595.28, 841.89))
    w.text(page["title"], 50, 790, 18)
    if "workedExample" in page and fault != "no-example":
        w.text(page["workedExample"], 50, 760)
    if fault == "label":
        w.text("Challenge Word", 50, 740)
    if fault == "font":
        w.text("Printer font", 50, 740, font=raw.FPDFText_LoadStandardFont(w.doc.raw, b"Helvetica"))
    side = 120
    for i, aid in enumerate(page["illustrations"]):
        x, y = 50 + i % 4 * 130, 600 - i // 4 * 140
        with Image.open(folder / assets[aid]["file"]) as im:
            im = im.convert("RGBA")
        wide, high = side, side * im.height / im.width
        if i == 0:
            if fault == "missing":
                continue
            if fault == "stretched":
                high *= 1.3
            if fault == "off-page":
                x = -20
            if fault == "coarse":
                im = im.resize((im.width // 4, im.height // 4))
            if fault == "other-art":
                with Image.open(folder / assets[next(a for a in assets if a != aid)]["file"]) as other:
                    im = other.convert("RGBA")
        w.image(im, x, y, wide, high)
        if i == 0 and fault == "covered":
            w.cover(x, y, wide / 2, high)
    if fault == "unlisted":
        with Image.open(folder / "art/reference/approved.png") as im:
            w.image(im.convert("RGBA"), 400, 200, 100, 94)
    lines, apart = (3, 60) if page["level"] == "A" else (4, 50) if page["level"] == "B" else (4, 40)
    if fault == "tight lines":
        lines, apart = 6, 22
    for n in range(lines):
        w.text("______________________________", 50, 180 - n * apart)
    if fault == "boxed":
        w.image(framed(300, 120), 300, 60, 150, 60)
    if fault == "study line":
        w.text(STUDY.replace("lantern", "________"), 50, 250)
    if fault == "study page":
        for n, line in enumerate((STUDY, "a lamp that you can carry", "The feather floats down to the grass.")):
            w.text(line, 50, 330 - n * 20)
    if fault == "write a sentence":
        w.text("Write the sentence on the line.", 50, 250)
    if fault == "answered":
        w.text("1. see a / " + page["workedExample"].rstrip(".").split()[-1] + " / I", 50, 210)
    if fault == "small spot":
        w.image(Image.new("RGB", (8, 8), (90, 90, 90)), 300, 300, 5, 5)
    if fault == "shared text":
        for n, line in enumerate(("Read the sentence and look at the picture.", "Write what you want to do this year.")):
            w.text(line, 50, 330 - n * 20)
    w.done()


def proof(folder, faults=None, without=()):
    plan, assets, w = load(folder, "plan/pages.json")["pages"], {a["id"]: a for a in load(folder, "art/inventory.json")["assets"]}, Writer()
    shown = [p for p in plan if (p["id"][1:] == "1" or p["id"] == "A4") and p["id"] not in without]
    for page in shown:
        student_page(w, folder, page, assets, (faults or {}).get(page["id"]))
    w.save(folder / "proof/proof.pdf")
    (folder / "proof/proof.json").write_text(json.dumps({"file": "proof/proof.pdf", "pageOf": {p["id"]: i + 1 for i, p in enumerate(shown)}}))


def build(folder, faults=None, name="2026_12_W05_Synthetic_New_Year_Complete_Pack_Under_Review.pdf"):
    plan, assets, w = load(folder, "plan/pages.json")["pages"], {a["id"]: a for a in load(folder, "art/inventory.json")["assets"]}, Writer()
    words, segments, levels, page_of, count = load(folder, "plan/vocabulary.json")["levels"], [], {}, {}, 0
    families = sorted(qa.FAMILIES)[:qa.RULES["minDistinctTaskTypes"]]

    def segment(sid, section, pages, **more):
        nonlocal count
        segments.append({"id": sid, "file": name, "section": section, "bookmark": sid, "orientation": "portrait", "duplex": "long-edge",
                         "range": [count + 1, count + len(pages)], "pages": pages, **more})
        count += len(pages)

    def plain(title):
        w.page()
        w.text(title, 50, 790)
        if title and title == (faults or {}).get("picture on"):
            with Image.open(folder / "art/reference/approved.png") as im:
                w.image(im.convert("RGBA"), 100, 400, 200, 188)
        w.done()

    segment("guide", "teacher-guide", [{"kind": "normal", "purpose": "teacher-guide"}] * 2)
    plain("Teacher Guide")
    plain("Print ranges")
    for level in LEVELS:
        first, mine = count + 1, [p for p in plan if p["level"] == level]
        for i, page in enumerate(mine):
            page_of[page["id"]] = first + i
            student_page(w, folder, page, assets, (faults or {}).get(page["id"]))
        segment("student-" + level, "student", [{"kind": "normal"}] * len(mine), level=level)
        plain("Answer Key " + level)
        segment("key-" + level, "answer-key", [{"kind": "normal", "purpose": "answer-key"}], level=level)
        names = [x["word"] for x in words[level]["words"]]
        levels[level] = {"moduleId": "MOD-" + level, "coreWords": [{"word": x["word"], "asset": x["asset"], "assetId": x["asset"]} for x in words[level]["words"]],
                         "vocabularyPages": [names[:6], names[6:]] if len(names) > 10 else [names],
                         "homework": [{"page": page_of[p["id"]], "purpose": p["id"]} for p in mine if p["kind"] == "homework"],
                         "tasks": [{"id": f"IT-{level}-{i}", "page": first + 3 + i, "type": f, "family": f, "purpose": str(i), "languageTarget": "names the taught words",
                                    "cognitiveOperation": "recall"} for i, f in enumerate(families)]}
        if any("extensionUse" in p for p in mine):
            levels[level]["pageExtension"] = {"reason": "Two reasoning pages before the long writing task.",
                                              "addedPages": [{"page": page_of[p["id"]], "use": p["extensionUse"]} for p in mine if "extensionUse" in p]}
    for band in AF["activityBands"]:
        plain("Cut out")
        plain("")
        segment("activity-" + band, "activity", [{"kind": "cutout", "purpose": "activity"}, {"kind": "blank"}], band=band)
    record = {level: {"targets": [{"id": x["word"] + ".n.01", "word": x["word"], "lemma": x["word"], "sense": x["sense"], "pos": x["pos"], "instructionalRole": x["role"],
                                   "provenance": "topic" if x["role"] == "topic" else "book", "sourceLocation": "synthetic", "difficultyRationale": "synthetic",
                                   "expectedOutcome": "recall" if x["role"] == "core" else "recognition", "spellingRequired": x["role"] == "core",
                                   "assessmentEligible": x["role"] not in qa.PLAN["optionalRoles"], "status": "new"} for x in d["words"]]} for level, d in words.items()}
    for old in (folder / "build").glob("*.pdf"):
        old.unlink()
    w.save(folder / "build" / name)
    manifest = {"schemaVersion": 2, "levelScheme": "af-v1", "policyVersion": qa.RULES["version"], "policyCommit": COMMIT, "topic": "Synthetic New Year", "levels": levels,
                "vocabularyPlan": {"version": "1", "comparedPacks": ["2026_12_W03_One", "2026_12_W04_Two"], "levels": record},
                "variety": {"previousPacks": ["2026_12_W03_One", "2026_12_W04_Two"]},
                "pack": {"id": "PK-2026-12-W05", "edition": {"id": "ED-teaching", "kind": "teaching", "version": "1"}, "dependency": "BOOK_DEPENDENT",
                         "rights": {k: "unknown" for k in qa.PACK["rightsScopes"]}, "lifecycle": {"status": "Under_Review"}},
                "files": [{"name": name, "sha256": gate.digest((folder / "build" / name).read_bytes()), "pages": count}], "printSegments": segments,
                "spreads": [{"segment": "student-A", "left": 4, "right": 5, "purpose": "reference beside practice"}],
                "reviews": {x: {"status": "PASS", "evidence": "synthetic"} for x in qa.RULES["requiredReviewIds"]}}
    (folder / "build/manifest.json").write_text(json.dumps(manifest))
    (folder / "build/build.json").write_text(json.dumps({"file": "build/" + name, "manifest": "build/manifest.json", "pageOf": page_of}))


# ---- the simulated reviewer and the comments of a pull request -----------------------------------------------------------

def packet(folder, kind, everything=False):
    p = gate.Pack(folder)
    if kind == "final":
        gate.g5(p, ARTIFACT)
        p.problems = []
    CODES.clear()
    made = gate.make_packet(p, kind, everything)
    return made, list(CODES)


SEEN = iter(range(10 ** 6))


def answer(folder, made, codes, reject=(), change=None):
    """Fill in the sheet as someone would who read every card: the planted errors are rejected, the rest is described."""
    pk, sheet = load(made, "packet.json"), load(made, "answers.blank.json")
    sheet["reviewer"] = "claude"
    say = lambda what: f"{what}, seen on its own as number {next(SEEN)}"
    for card, code, a in zip(pk["cards"], codes, sheet["cards"]):
        truth, item = next((k, i) for i in pk["contents"] for k in ("real", "control") if gate.seal(pk["salt"], code, k, i, pk["contents"][i]) == card["seal"])
        good = truth == "real" and item not in reject
        a.update(seen=code, item=item, verdict="pass" if good else "fail", checks={k: good for k in a["checks"]}, observed=say("the drawing of this card"))
        if "child" in a:
            a["child"].update({k: say(f"the {k} thing for this child") for k in gate.REVIEW["childRun"]["fields"]}, result="alone")
    if pk["sheet"]:
        sheet["sheet"] = {"seen": codes[-1], "verdict": "fail" if "sheet" in reject else "pass", "observed": say("same line and colour as the reference")}
    for q, a in zip(pk["questions"], sheet["questions"]):
        a.update(verdict="fail" if q["id"] in reject else "pass", observed=say("the text was read and answered"), quotes=[next(t for t in q["text"] if len(t) >= 6)[:40]])
    if change:
        change(sheet, pk)
    (made / "answers.json").write_text(json.dumps(sheet, ensure_ascii=False))
    return made


def reviewed(folder, kind, reject=(), change=None, everything=False):
    made, codes = packet(folder, kind, everything)
    return answer(folder, made, codes, reject, change)


def comment(body, app="claude", login=gate.RULES["ownerLogin"], edited=False):
    slug = gate.RULES["providers"].get(app, {}).get("githubApp", app)
    return {"user": {"login": login}, "body": body, "performed_via_github_app": {"slug": slug} if app else None,
            "created_at": "2026-12-29T10:00:00Z", "updated_at": "2026-12-29T11:00:00Z" if edited else "2026-12-29T10:00:00Z"}


def signatures(folder, app="claude"):
    folders = sorted((folder / "review").iterdir())
    return [comment(gate.packet_line(f) + "\n\nA review is open.", "github-actions", "github-actions[bot]") for f in folders if (f / "packet.json").exists()] + \
        [comment("Review done.\n" + gate.signing_line(f), app) for f in folders if (f / "answers.json").exists()]


def fake_artifact(p, manifest):
    return {"fail": [], "review": [{"code": "CROP", "where": "p.3", "message": "look at this"}], "human": [["SRC-01", "Sources: opened and compared by a person or another AI?"]]}, ""


ARTIFACT = fake_artifact


def run(folder, comments="signed", **k):
    return gate.check(folder, signatures(folder) if comments == "signed" else comments, today="2026-12-29", artifact=k.pop("artifact", ARTIFACT), **k)


def codes_of(state):
    return {x["code"] for x in state["problems"]}


def expect(what, state, gate_id, code, kind="FAIL", actor=None, where=None):
    hits = [x for x in state["problems"] if x["code"] == code]
    assert hits, f"{what}: expected {code}, found {sorted(codes_of(state))} at {state['stage']}"
    assert state["stage"] == gate_id and state["gates"][gate_id] == kind, f"{what}: stopped at {state['stage']} as {state['gates'][state['stage']]}"
    assert all(state["gates"][g] == "WAITING" for g in gate.GATES[gate.GATES.index(gate_id) + 1:]), what
    assert actor is None or state["next"]["actor"] == actor, f"{what}: next is {state['next']['actor']}"
    assert where is None or any(where in x["where"] for x in hits), f"{what}: {[x['where'] for x in hits]}"


# ---- the tests ---------------------------------------------------------------------------------------------------------------

def main():
    began = time.time()
    tmp = Path(tempfile.mkdtemp())
    base = tmp / "base"
    keep = {}

    def snapshot(name):
        keep[name] = tmp / ("at-" + name)
        shutil.copytree(base, keep[name])

    # -- one pack, from the empty folder to the owner's approval
    first = gate.init(tmp / "empty", "2026_12_W05_Test", 1, LEVELS)
    assert first["stage"] == "G0" and first["next"]["actor"] == "producer"
    start(base)
    s = run(base)
    assert s["stage"] == "G2" and codes_of(s) == {"REV-07/packet-needed"} and s["next"]["actor"] == "engineer", (codes_of(s), s["next"], s["problems"][:2])
    snapshot("plan")
    reviewed(base, "design")
    s = run(base)
    assert s["gates"]["G2"] == "PASS" and codes_of(s) == {"ART-03/not-made"} and s["next"]["actor"] == "producer", (codes_of(s), s["next"], s["problems"][:2])
    snapshot("no-art")
    draw_all(base)
    s = run(base)
    assert codes_of(s) == {"REV-07/packet-needed"} and s["stage"] == "G3", (codes_of(s), s["next"], s["problems"][:2])
    snapshot("drawn")
    reviewed(base, "artwork")
    s = run(base)
    assert s["gates"]["G3"] == "PASS" and codes_of(s) == {"PDF-01/no-proof"}, (codes_of(s), s["next"], s["problems"][:2])
    snapshot("art")
    proof(base)
    assert codes_of(run(base)) == {"REV-07/packet-needed"}
    snapshot("proof-open")
    reviewed(base, "proof")
    s = run(base)
    assert s["gates"]["G4"] == "PASS" and codes_of(s) == {"PDF-01/no-build"}, (codes_of(s), s["next"], s["problems"][:2])
    snapshot("proof")
    build(base)
    s = run(base)
    assert s["gates"]["G5"] == "PASS" and codes_of(s) == {"REV-07/packet-needed"}, s["problems"][:5]
    snapshot("built")
    reviewed(base, "final")
    s = run(base)
    assert s["status"] == "READY FOR OWNER REVIEW" and s["next"]["actor"] == "owner" and (base / "REPORT.md").exists(), (s["status"], s["problems"][:5])
    snapshot("ready")
    line = s["problems"][0]["expected"]
    assert line.startswith("APPROVE 2026_12_W05_Synthetic_New_Year r1 ") and line in (base / "REPORT.md").read_text(encoding="utf-8")
    s = run(base, signatures(base) + [comment(line, None)])
    assert s["status"] == "APPROVED" and s["next"]["actor"] == "none"
    assert run(base, None)["status"] == "CHECKED, REVIEWER NOT VERIFIED"
    print(f"full run {time.time() - began:.0f}s", flush=True)
    jobs = [(what, *rest) for what, *rest in corrections() + faults()]
    if len(sys.argv) > 1:                       # only the tests whose name holds this text
        jobs = [j for j in jobs if sys.argv[1] in j[0]]
    names = [j[0] for j in jobs]
    assert len(names) == len(set(names)), "two tests share a name"
    global KEEP, TMP, JOBS
    KEEP, TMP, JOBS = keep, tmp, jobs
    with multiprocessing.get_context("fork").Pool(4) as pool:       # each fault has its own copy of the pack
        wrong = [x for x in pool.imap_unordered(one, range(len(jobs))) if x]
    print("\n".join("FAILED  " + x for x in wrong))
    print(f"{'FAIL' if wrong else 'PASS'}: {len(jobs) - len(wrong)} of {len(jobs)} repeated failures ended where they should, in {time.time() - began:.0f}s")
    shutil.rmtree(tmp)
    return 1 if wrong else 0


def one(i):
    what, at, change, *rest = JOBS[i]
    random.seed(i)
    folder = TMP / f"job-{i}"
    shutil.copytree(KEEP[at], folder)
    try:
        if callable(rest[0]):
            rest[0](folder)
        else:
            more = change(folder)
            expect(what, run(folder, **(more if isinstance(more, dict) else {})), *rest[:2], **(rest[2] if len(rest) > 2 else {}))
    except Exception as e:
        return f"{what}: {type(e).__name__}: {str(e)[:600]}"
    finally:
        shutil.rmtree(folder)
    return None


def word(v, level, i=0):
    return v["levels"][level]["words"][i]


def job(change):
    return lambda f: edit(f, "job.json", change)


def sources(change):
    return lambda f: edit(f, "sources.json", lambda s: change({x["id"]: x for x in s["sources"]}))


def vocabulary(change):
    return lambda f: edit(f, "plan/vocabulary.json", change)


def pages(change):
    return lambda f: edit(f, "plan/pages.json", lambda v: change({x["id"]: x for x in v["pages"]}))


def repeated_word(f):
    def change(v):
        old, new = v["levels"]["D"]["words"][0], v["levels"]["E"]["words"][0]
        new.update(word=old["word"], definition=old["definition"].upper())
    edit(f, "plan/vocabulary.json", change)


def assets(change):
    return lambda f: edit(f, "art/inventory.json", lambda v: change({x["id"]: x for x in v["assets"]}))


def art(name, change):
    """Rewrite one finished picture."""
    def go(f):
        path = f / f"art/files/{name}.png"
        with Image.open(path) as im:
            change(im.convert("RGBA")).save(path)
    return go


def neighbour(im):
    ImageDraw.Draw(im).rectangle((0, 250, 24, 300), fill=(200, 30, 30, 255))
    return im


def bordered(im):
    """As it comes out of a sheet of drawings: cut through the drawing, with the grain of the sheet, laid on pure white."""
    sheet = gate.on_white(im)
    grain = Image.effect_noise(sheet.size, 3).point(lambda v: max(0, min(255, 122 + v)))
    cut = Image.composite(grain.convert("RGB"), sheet, sheet.convert("L").point(lambda v: 255 if v == 255 else 0)).crop((200, 0, 660, 620))
    out = Image.new("RGB", (660, 820), "white")
    out.paste(cut.resize((632, 792)), (14, 14))
    return out.convert("RGBA")


def flat_shape(im):
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(out).ellipse((120, 120, 520, 520), fill=(240, 170, 40, 255))
    return out


def reworked(im):
    """The same drawing again, smaller, turned round and with other margins."""
    out = Image.new("RGBA", (900, 860), (0, 0, 0, 0))
    out.alpha_composite(im.transpose(Image.FLIP_LEFT_RIGHT).resize((726, 682), Image.LANCZOS), (90, 90))
    return out


def svg(f):
    (f / "art/files/clock.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'><circle r='9'/></svg>")
    assets(lambda a: a["AS-clock"].update(file="art/files/clock.svg"))(f)


def two(*steps):
    def go(f):
        out = None
        for step in steps:
            out = step(f) or out
        return out
    return go


def manifest(change):
    return lambda f: edit(f, "build/manifest.json", change)


def sheet(kind, change=None, reject=()):
    return lambda f: reviewed(f, kind, reject, change) and None


def found_by_file_check(code, message):
    def report(p, path):
        return {"fail": [{"code": code, "where": "p.1", "message": message}], "review": [], "human": []}, ""
    return lambda f: {"artifact": report}


def first_real(s, pk):
    return next(a for a in s["cards"] if a["verdict"] == "pass")


def child(item, reject=False, **told):
    """The run as the child on one page, told otherwise; every card of that page is changed, the planted one too."""
    def change(s, pk):
        for a in s["cards"]:
            if a["item"] == item:
                a["child"].update(told)
                if reject:
                    a.update(verdict="fail")
    return change


def faults():
    """(what went wrong in an earlier pack or could be tried, the stage it starts from, the change, the gate, the code, more)."""
    todo = {"kind": "NOT CHECKED"}
    again, reviewer = {"kind": "NOT CHECKED", "actor": "engineer"}, {"kind": "NOT CHECKED", "actor": "reviewer"}
    owner = {"kind": "NOT CHECKED", "actor": "owner"}
    own = lambda s: s["SRC-own"]
    return [
        # -- G0: rules, request, roles (P01, P02, P10, P11)
        ("P01 a legacy three-level pack", "plan", job(lambda j: j.update(levelScheme="abcde-v1", levels=["AB", "C", "DE"])), "G0", "POL-01/level-scheme"),
        ("P01 Level F is missing", "plan", job(lambda j: j["levels"].remove("F")), "G0", "POL-01/level-missing"),
        ("P02 a rule file was not read", "plan", job(lambda j: j["policy"]["files"].pop("AGENTS.md")), "G0", "POL-02/policy-file-not-read", {"where": "AGENTS.md"}),
        ("P02 an older rule file was read", "plan", job(lambda j: j["policy"]["files"].update({"AGENTS.md": "0" * 64})), "G0", "POL-02/policy-file-differs"),
        ("P10 a question is carried out", "plan", job(lambda j: j["request"].update(intent="ASK")), "G0", "DEC-01/no-request"),
        ("P10 a proposal is applied before approval", "plan", job(lambda j: j["decisions"][1].update(applied=True)), "G0", "DEC-01/proposal-applied"),
        ("P10 a discussion is recorded as approval", "plan", job(lambda j: j["decisions"][0].update(intent="ASK")), "G0", "DEC-01/discussion-as-approval"),
        ("P10 an approval without the owner's words", "plan", job(lambda j: j["decisions"][0].pop("quote")), "G0", "DEC-01/approval-without-evidence"),
        ("P11 the producer reviews its own work", "ready", job(lambda j: j["roles"].update(reviewer="chatgpt")), "G0", "REV-01/producer-reviews-itself"),
        ("P09 the approved reference was only located", "plan", job(lambda j: j["references"][0].update(access="located")), "G0", "SRC-02/reference-not-opened"),
        ("the approved reference is no picture", "plan", lambda f: (f / "art/reference/approved.png").write_text("see chat"), "G0", "SRC-02/reference-missing"),
        ("a routine matter is put to the owner", "plan", job(lambda j: j["ownerQuestions"].append({"id": "Q-1", "category": "spelling", "question": "Fix it?"})), "G0", "DEC-02/routine-question"),
        ("an owner decision is still open", "plan", job(lambda j: j["ownerQuestions"].append({"id": "Q-1", "category": "scope-change", "question": "Add a level?"})), "G0", "DEC-02/owner-answer", owner),
        ("P11 the pack appoints a reviewer of its own", "ready", job(lambda j: j["roles"].update(producer="claude", reviewer="chatgpt")), "G0", "REV-01/roles"),
        ("a field holds a list instead of text", "plan", job(lambda j: j["request"].update(quote=["yes"])), "G0", "STA-01/wrong-type", {"where": "quote"}),
        ("an ignore file hides the reviews", "ready", lambda f: (f / ".gitignore").write_text("review/") and None, "G0", "STA-01/hidden-rule"),
        ("an unreadable job file", "ready", lambda f: (f / "job.json").write_text("{"), "G0", "STA-01/unreadable-file"),
        # -- G1: rights and sources (P09, commercial rights)
        ("P09 a source was located, not opened", "plan", sources(lambda s: own(s).update(access="located")), "G1", "SRC-02/source-not-opened"),
        ("a third-party worksheet of unknown rights", "plan", sources(lambda s: s["SRC-sheet"].update(status="used", commercialUse="unknown", access="opened", license="?", evidence="?")), "G1", "RGT-02/not-cleared"),
        ("a font without license evidence", "plan", sources(lambda s: s["SRC-font"].update(evidence="")), "G1", "RGT-01/no-evidence"),
        ("null as license evidence", "plan", sources(lambda s: s["SRC-font"].update(license=None)), "G1", "RGT-01/no-evidence"),
        ("text of a trade book is reproduced", "plan", sources(lambda s: s["SRC-book"].update(reproduced=True)), "G1", "RGT-02/reproduced"),
        ("an imitation of a protected work", "plan", sources(lambda s: s["SRC-art"].update(derivedFrom=["SRC-sheet"])), "G1", "RGT-03/derived-from-uncleared"),
        ("rights found unclear after the pack was finished", "ready", sources(lambda s: s["SRC-art"].update(commercialUse="unknown")), "G1", "RGT-02/not-cleared"),
        ("no rights inventory", "plan", lambda f: edit(f, "sources.json", lambda s: s.update(sources=[])), "G1", "RGT-01/no-inventory", todo),
        # -- G2: the plan (P03, P06, P08, wrong attribution)
        ("P08 Level C with one word too few", "plan", vocabulary(lambda v: v["levels"]["C"]["words"].pop()), "G2", "EDU-01/word-count", {"where": "C"}),
        ("a Level D mix without its Challenge word", "plan", vocabulary(lambda v: word(v, "D", -1).update(role="topic")), "G2", "EDU-01/word-mix"),
        ("a word credited to an excluded source", "plan", vocabulary(lambda v: word(v, "A").update(source="SRC-sheet")), "G2", "SRC-03/word-source"),
        ("a book word without its place in the book", "plan", vocabulary(lambda v: word(v, "A").update(source="SRC-book")), "G2", "SRC-03/word-location"),
        ("P06 a Level A page without a worked example", "plan", pages(lambda g: g["A4"].pop("workedExample")), "G2", "EDU-03/no-worked-example", {"where": "A4"}),
        ("a role label in a page title", "plan", pages(lambda g: g["D4"].update(title="Challenge Words")), "G2", "EDU-04/role-label"),
        ("Level A grows to nine pages", "plan", pages(lambda g: g["A4"].update(extensionUse="reading")), "G2", "EDU-02/page-extension", {"where": "A"}),
        ("extra pages used for more homework", "plan", pages(lambda g: g["F9"].update(extensionUse="writing")), "G2", "EDU-02/page-extension", {"where": "F"}),
        ("extra pages without a reason", "plan", lambda f: edit(f, "plan/pages.json", lambda v: v.update(extensions={})), "G2", "EDU-02/page-extension"),
        ("a third homework page", "plan", pages(lambda g: g["B4"].update(kind="homework")), "G2", "EDU-02/homework-count"),
        ("P03 the reviewer rejects a Level A sentence", "plan", sheet("design", reject=("A/level-fit",)), "G2", "REV-10/design-rejected", {"actor": "producer", "where": "A/level-fit"}),
        # -- G3: pictures (P04, P05, I01-I10)
        ("P04 a PDF is laid out before the pictures are approved", "drawn", lambda f: proof(f), "G3", "ART-02/pdf-before-artwork"),
        ("I a word has no picture", "drawn", two(vocabulary(lambda v: word(v, "B").pop("asset")), sheet("design")), "G3", "ART-01/word-without-picture", {"where": "B"}),
        ("I two words share one picture", "drawn", two(vocabulary(lambda v: word(v, "B", 1).update(asset=word(v, "B")["asset"])), sheet("design")), "G3", "ART-06/one-picture-two-words"),
        ("I a page has no picture and no reason", "drawn", two(pages(lambda g: g["A4"].update(illustrations=[])), sheet("design")), "G3", "ART-01/page-pictures", {"where": "A4"}),
        ("I a page asks for a picture nobody listed", "drawn", two(pages(lambda g: g["A4"].update(illustrations=["AS-nothing"])), sheet("design")), "G3", "ART-01/picture-not-in-inventory"),
        ("I a vector drawing stands in for the picture", "drawn", svg, "G3", "ART-03/not-a-finished-picture"),
        ("I a flat shape stands in for the picture", "drawn", art("clock", flat_shape), "G3", "ART-05/primitive", {"where": "AS-clock"}),
        ("I one drawing for two meanings", "drawn", lambda f: shutil.copy(f / "art/files/clock.png", f / "art/files/bell.png") and None, "G3", "ART-06/same-drawing-two-meanings"),
        ("I the same drawing turned round and resized", "drawn", lambda f: (shutil.copy(f / "art/files/clock.png", f / "art/files/bell.png"), art("bell", reworked)(f)) and None, "G3", "ART-06/same-drawing-two-meanings"),
        ("I a drawing cut off at the edge", "drawn", art("clock", lambda im: im.crop((150, 0, 660, 620)).resize((660, 802))), "G3", "ART-04/cut-at-edge"),
        ("I a cut drawing behind a clean white border", "drawn", art("clock", bordered), "G3", "ART-04/cut-at-edge", {"where": "AS-clock"}),
        ("P04 a PDF is hidden in another folder", "drawn", lambda f: (proof(f), (f / "proof/proof.pdf").rename(f / "plan/early.PDF"), (f / "proof/proof.json").unlink()) and None, "G3", "ART-02/pdf-before-artwork"),
        ("I a piece of the neighbouring picture", "drawn", art("clock", neighbour), "G3", "ART-04/loose-piece"),
        ("I a picture too small to print", "drawn", art("clock", lambda im: im.resize((330, 310))), "G3", "ART-04/too-small"),
        ("I an empty picture", "drawn", art("clock", lambda im: Image.new("RGBA", im.size, "white")), "G3", "ART-04/blank"),
        ("I a picture that cannot be made is a blocker", "drawn", assets(lambda a: a["AS-clock"].update(status="blocked", blocker="the generator refused it")), "G3", "ART-01/blocked", todo),
        ("I a picture from an excluded source", "drawn", assets(lambda a: a["AS-clock"].update(source="SRC-sheet")), "G3", "RGT-02/picture-source"),
        ("I a picture without a recorded meaning", "drawn", assets(lambda a: a["AS-clock"].update(depicts="")), "G3", "ART-01/meaning"),
        ("I the reviewer rejects a wrong meaning", "drawn", sheet("artwork", reject=("AS-clock",)), "G3", "REV-10/artwork-rejected", {"actor": "producer", "where": "AS-clock"}),
        ("I the pack does not look like the approved reference", "drawn", sheet("artwork", reject=("sheet",)), "G3", "REV-10/artwork-rejected", {"where": "sheet"}),
        # -- the review itself (P11, I10: checked without looking)
        ("I10 a review without opening the cards", "drawn", sheet("artwork", lambda s, pk: [a.update(seen="") for a in s["cards"]]), "G3", "REV-03/card-not-opened", again),
        ("I10 everything is passed, planted errors too", "drawn", sheet("artwork", lambda s, pk: [a.update(verdict="pass", checks=dict.fromkeys(a["checks"], True)) for a in s["cards"]]), "G3", "REV-05/planted-error-missed", again),
        ("a card is left out", "drawn", sheet("artwork", lambda s, pk: s["cards"].pop()), "G3", "REV-03/card-not-answered", again),
        ("one sentence for every card", "drawn", sheet("artwork", lambda s, pk: [a.update(observed="looks good and is complete") for a in s["cards"]]), "G3", "REV-04/copied-observation", again),
        ("the plan is copied back as an observation", "drawn", sheet("artwork", lambda s, pk: (lambda a: a.update(observed=f"one whole {a['item'][3:]} on its own"))(first_real(s, pk))), "G3", "REV-04/no-observation", again),
        ("the contact sheet was not opened", "drawn", sheet("artwork", lambda s, pk: s["sheet"].update(seen="AAAAAAA")), "G3", "REV-03/card-not-opened", again),
        ("a quote that is not in the plan", "plan", sheet("design", lambda s, pk: s["questions"][0].update(quotes=["never written anywhere"])), "G2", "REV-04/quote-not-found", again),
        ("a design question is left empty", "plan", sheet("design", lambda s, pk: s["questions"][0].update(observed="ok")), "G2", "REV-03/question-not-answered", again),
        ("the review is signed by the producer's app", "art", lambda f: {"comments": signatures(f, "chatgpt")}, "G2", "REV-06/not-signed", reviewer),
        ("the review is signed by nobody", "art", lambda f: {"comments": [c for c in signatures(f) if "PACKET" in c["body"]]}, "G2", "REV-06/not-signed", reviewer),
        ("a packet that the workflow did not make", "art", lambda f: {"comments": [c for c in signatures(f) if "PACKET" not in c["body"]]}, "G2", "REV-06/packet-not-from-workflow", again),
        ("an answer sheet is edited after it was signed", "art", lambda f: (lambda c: (edit(next((f / "review").glob("artwork*")), "answers.json", lambda s: s["sheet"].update(observed="another view of the same sheet")), {"comments": c})[1])(signatures(f)), "G3", "REV-06/not-signed", reviewer),
        ("a card is swapped after the review", "art", lambda f: shutil.copy(f / "art/reference/approved.png", next((f / "review").glob("artwork*")) / "cards/card-01.png") and None, "G3", "REV-02/card-changed", again),
        # -- G4: the A4 proof (P04, P05)
        ("a proof on Letter paper", "art", lambda f: proof(f, {"A1": "letter"}), "G4", "PDF-01/not-a4"),
        ("P04 the approved picture is replaced on the page", "art", lambda f: proof(f, {"A4": "other-art"}), "G4", "PLC-01/not-as-drawn", {"where": "A4"}),
        ("P05 a stretched picture", "art", lambda f: proof(f, {"A4": "stretched"}), "G4", "PLC-02/stretched"),
        ("a font that is not embedded", "art", lambda f: proof(f, {"A4": "font"}), "G4", "PDF-01/font-not-embedded"),
        ("a level without a proof page", "art", lambda f: proof(f, without=("C1",)), "G4", "PDF-02/level-not-proofed"),
        ("P04 the reviewer finds the approved design lost", "art", lambda f: (proof(f), reviewed(f, "proof", ("A1",))) and None, "G4", "REV-10/proof-rejected", {"where": "A1"}),
        ("a damaged proof page is passed", "art", lambda f: (proof(f), reviewed(f, "proof", (), lambda s, pk: [a.update(verdict="pass", checks=dict.fromkeys(a["checks"], True)) for a in s["cards"]])) and None, "G4", "REV-05/planted-error-missed", again),
        ("the proof is a file of another folder", "art", lambda f: (proof(f), edit(f, "proof/proof.json", lambda v: v.update(file="build/proof.pdf")), (f / "proof/proof.pdf").rename(f / "build/proof.pdf")) and None, "G4", "PDF-01/wrong-place"),
        ("the proof has a page that nobody planned", "art", lambda f: (proof(f), edit(f, "proof/proof.json", lambda v: v["pageOf"].pop("A4"))) and None, "G4", "PDF-02/page-map"),
        # -- G5: the complete file (P05-P08)
        # (the plan of a level comes first: what a child is asked to write, and words that come back)
        ("a Pre-K page that asks for sentences", "plan", pages(lambda g: g["A5"].update(writing="sentence")), "G2", "EDU-06/writing-above-level", {"where": "A5"}),
        ("a page that does not say how much a child writes", "plan", pages(lambda g: g["C5"].pop("writing") and None), "G2", "EDU-06/writing-not-planned", {"where": "C5"}),
        ("a word comes back at the next level with the same definition", "plan", repeated_word, "G2", "EDU-05/same-wording-at-two-levels", {"where": "D and E"}),
        ("a strange picture on an activity page", "proof", lambda f: build(f, {"picture on": "Cut out"}), "G5", "PLC-01/unlisted-picture", {"where": "p."}),
        ("the worked example gives away an exercise item", "proof", lambda f: build(f, {"A5": "answered"}), "G5", "BLD-01/example-gives-answer", {"where": "A5"}),
        ("P05 a planned picture is missing in the file", "proof", lambda f: build(f, {"B3": "missing"}), "G5", "PLC-01/not-as-drawn", {"where": "B3"}),
        ("P05 a picture is half covered", "proof", lambda f: build(f, {"B3": "covered"}), "G5", "PLC-01/not-as-drawn", {"where": "B3"}),
        ("P05 a picture runs off the page", "proof", lambda f: build(f, {"B3": "off-page"}), "G5", "PLC-02/off-page"),
        ("a picture printed too coarse", "proof", lambda f: build(f, {"B3": "coarse"}), "G5", "PLC-02/coarse"),
        ("a picture nobody planned", "proof", lambda f: build(f, {"B3": "unlisted"}), "G5", "PLC-01/unlisted-picture"),
        ("P06 the worked example is planned but not printed", "proof", lambda f: build(f, {"A4": "no-example"}), "G5", "BLD-01/example-not-printed"),
        ("a role label is printed", "proof", lambda f: build(f, {"F5": "label"}), "G5", "EDU-04/role-label"),
        ("P07 a stale print range", "built", manifest(lambda m: m["printSegments"][-1].update(range=[1, 2])), "G5", "BLD-02/manifest"),
        ("P07 a cut-out without its blank back", "built", manifest(lambda m: m["printSegments"][-1]["pages"][1].update(kind="normal")), "G5", "BLD-02/manifest"),
        ("P08 the file was changed after its manifest", "built", lambda f: next((f / "build").glob("*.pdf")).open("ab").write(b"\n%changed\n") and None, "G5", "BLD-02/another-pdf"),
        ("P01 the file follows an older policy commit", "built", manifest(lambda m: m.update(policyCommit="a" * 40)), "G5", "BLD-02/policy-commit"),
        ("a word of the file is not the planned word", "built", manifest(lambda m: m["levels"]["A"]["coreWords"][0].update(word="other")), "G5", "BLD-03/words-differ-from-plan"),
        ("another role than planned", "built", manifest(lambda m: m["vocabularyPlan"]["levels"]["F"]["targets"][0].update(instructionalRole="topic", spellingRequired=False)), "G5", "BLD-03/role-differs-from-plan"),
        ("a student page in the answer key", "built", lambda f: edit(f, "build/build.json", lambda b: b["pageOf"].update(A8=b["pageOf"]["A8"] + 1)), "G5", "BLD-03/page-outside-its-level"),
        ("the file check finds a fault", "built", found_by_file_check("TXT-01", "text is cut off"), "G5", "BLD-04/TXT-01"),
        ("the file check could not run", "built", lambda f: {"artifact": lambda p, m: (None, "no module named fitz")}, "G5", "BLD-04/file-check-not-run", {"kind": "NOT CHECKED", "actor": "engineer"}),
        # -- G6 and G7
        ("the reviewer finds a second right answer", "built", sheet("final", reject=("C/answers",)), "G6", "REV-10/final-rejected", {"where": "C/answers"}),
        ("a page is passed and nobody did it as the child", "built", sheet("final", child("A5", first="", does="", trouble="", result="")), "G6", "REV-09/child-run-missing", again),
        ("the run says there is no trouble and not why", "built", sheet("final", child("C4", trouble="none")), "G6", "REV-09/child-run-missing", again),
        ("a child needs help and nobody says which", "built", sheet("final", child("B4", result="helped")), "G6", "REV-09/child-run-missing", again),
        ("a page passes although the child gets stuck", "built", sheet("final", child("A5", result="stuck")), "G6", "REV-09/passed-although-stuck", again),
        ("the key is right and the child misreads the page", "built", sheet("final", child("A5", True, result="stuck", trouble="takes the boxes below the pictures for their names")), "G6", "REV-10/final-rejected", {"actor": "producer", "where": "A5"}),
        ("the child gets stuck on the proof already", "art", lambda f: (proof(f), reviewed(f, "proof", (), child("A4", True, result="stuck"))) and None, "G4", "REV-10/proof-rejected", {"where": "A4"}),
        ("one run is copied to every page", "built", sheet("final", lambda s, pk: [a["child"].update(does="writes the word on the line") for a in s["cards"] if "child" in a]), "G6", "REV-04/copied-observation", again),
        ("the approval names an older file", "ready", lambda f: {"comments": signatures(f) + [comment("APPROVE 2026_12_W05_Synthetic_New_Year r1 00000000", None)]}, "G7", "REL-01/not-approved", owner),
        ("an AI writes the approval", "ready", lambda f: {"comments": signatures(f) + [comment(approval(f), "claude")]}, "G7", "REL-01/not-approved", owner),
        ("the approval was edited after it was posted", "ready", lambda f: {"comments": signatures(f) + [comment(approval(f), None, edited=True)]}, "G7", "REL-01/not-approved", owner),
        ("somebody else writes the approval", "ready", lambda f: {"comments": signatures(f) + [comment(approval(f), None, "passer-by")]}, "G7", "REL-01/not-approved", owner),
    ]


def approval(f):
    sha = gate.digest(next((f / "build").glob("*.pdf")).read_bytes())
    return f"APPROVE 2026_12_W05_Synthetic_New_Year r1 {sha[:8]}"


def corrections():
    """What happens after a fault: only what changed is reviewed again, and nothing is forgotten."""
    def ok(condition, *shown):
        assert condition, shown

    def one_picture_again(f):
        drawing(f / "art/files/clock.png", "a new clock")
        s = run(f)
        ok(s["stage"] == "G3" and codes_of(s) == {"REV-07/packet-needed"}, s["problems"][:2])
        ok(s["invalidated"]["changedFiles"] == ["art/files/clock.png"] and s["invalidated"]["gatesCheckedAgain"] == ["G3", "G4", "G5", "G6"], s["invalidated"])
        ok(not (f / "REPORT.md").exists(), "the report of the earlier file is still there")
        made = reviewed(f, "artwork")
        ok(set(load(made, "packet.json")["contents"]) == {"AS-clock"}, "more than the new picture is reviewed again")
        s = run(f)
        ok(s["stage"] == "G4" and "PLC-01/not-as-drawn" in codes_of(s) and all(x["where"].startswith("A") for x in s["problems"]), s["problems"][:3])
        proof(f)
        made = reviewed(f, "proof")
        ok(set(load(made, "packet.json")["contents"]) <= {"A1", "A4"}, load(made, "packet.json")["contents"].keys())
        ok(run(f)["stage"] == "G5")

    def out_of_scope(f):
        def revise(j):
            j.update(revision=2)
            j["revisions"].append({"revision": 2, "reason": "a new line on page A4", "pages": ["A4"], "issues": []})
        edit(f, "job.json", revise)
        build(f, {"A4": None, "D5": "label"})
        edit(f, "plan/pages.json", lambda v: None)
        s = run(f)
        ok("EDU-04/role-label" in codes_of(s), s["problems"][:2])
        plan = load(f, "plan/pages.json")
        build_with_title(f, "D5", "A silently changed page")
        s = run(f)
        ok(any(x["code"] == "CHG-01/changed-outside-scope" and x["where"].startswith("D5") for x in s["problems"]), s["stage"], s["problems"][:3])
        ok(sum(x["code"] == "CHG-01/changed-outside-scope" for x in s["problems"]) == 1, "an unchanged page was reported")

    def build_with_title(f, pid, title):
        before = (f / "plan/pages.json").read_text()
        pages(lambda g: g[pid].update(title=title))(f)
        build(f)
        (f / "plan/pages.json").write_text(before)

    def resume(f):
        (f / "HANDOFF.md").unlink()
        (f / "state.json").unlink()
        s = run(f)
        ok(s["status"] == "READY FOR OWNER REVIEW" and "Next: **owner**" in (f / "HANDOFF.md").read_text(), s["status"])

    def false_state(f):
        state = load(f, "state.json")
        state.update(gates=dict.fromkeys(state["gates"], "PASS"), status="APPROVED")
        (f / "state.json").write_text(json.dumps(state))
        ok(run(f)["stage"] == "G2", "a recorded PASS was believed")
        (f / "state.json").write_text(json.dumps(state))
        qa_off = subprocess.run([sys.executable, str(HERE / "production-gate.py"), "check", str(f), "--verify"], capture_output=True, text=True)
        ok(qa_off.returncode == 1 and "STA-03/state-differs" in qa_off.stdout, qa_off.stdout[-300:], qa_off.stderr[-300:])

    def limits(f):
        for i in range(4):
            Image.new("RGBA", (300 + i, 300), (0, 0, 0, 0)).save(f / "art/files/clock.png")
            s = run(f)
            book = load(f, "issues.json")["issues"]
            mine = next(x for x in book if x["code"] == "ART-04/too-small")
            ok(mine["failedCorrections"] == i, mine)
            ok(("LOP-01/diagnosis" in codes_of(s)) == (i == 2) and ("LOP-02/escalated" in codes_of(s)) == (i == 3), i, codes_of(s))
        ok(s["next"]["actor"] == "owner" and s["status"] == "BLOCKED", s["next"])
        drawing(f / "art/files/clock.png", "AS-clock")
        ok(run(f, signatures(f) + [comment("CONTINUE " + mine["id"], None)])["next"]["actor"] == "engineer")
        ok(all(x["status"] == "closed" and x["retest"] for x in load(f, "issues.json")["issues"]), load(f, "issues.json"))

    def forgotten(f):
        art("clock", lambda im: im.resize((330, 310)))(f)
        run(f)
        earlier = f.parent / (f.name + "-earlier")
        shutil.copytree(f, earlier)
        (f / "issues.json").write_text('{"issues": []}')
        drawing(f / "art/files/clock.png", "AS-clock")
        answers = next((f / "review").glob("design*")) / "answers.json"
        answers.write_text(answers.read_text() + "\n")
        s = run(f, history=earlier)
        shutil.rmtree(earlier)
        said = [x["observed"] for x in s["problems"] if x["code"] == "LOP-03/history-changed"]
        ok(len(said) == 2 and any("ISS-001 was removed" in x for x in said) and any("answers.json" in x for x in said), said)

    def rejected_then_corrected(f):
        reviewed(f, "artwork", ("AS-clock",))
        s = run(f)
        ok(s["next"]["actor"] == "producer" and codes_of(s) == {"REV-10/artwork-rejected"}, s["problems"][:2])
        drawing(f / "art/files/clock.png", "a better clock")
        run(f)
        issue = next(x for x in load(f, "issues.json")["issues"] if x["where"] == "AS-clock")
        ok(issue["status"] == "corrected, waiting for its retest", issue)
        made = reviewed(f, "artwork")
        ok(set(load(made, "packet.json")["contents"]) == {"AS-clock"})
        ok(run(f)["gates"]["G3"] == "PASS")
        issue = next(x for x in load(f, "issues.json")["issues"] if x["where"] == "AS-clock")
        ok(issue["status"] == "closed" and issue["retest"]["result"] == "not found again", issue)

    def design_per_level(f):
        vocabulary(lambda v: word(v, "B").update(definition="A better definition of the word."))(f)
        ok(run(f)["stage"] == "G2")
        asked = {q["id"] for q in load(reviewed(f, "design"), "packet.json")["questions"]}
        ok(asked == {f"B/{q}" for q in gate.REVIEW["designPerLevel"]} | {f"pack/{q}" for q in gate.REVIEW["designPack"]}, asked)

    def review_limit(f):
        for i in range(3):
            reviewed(f, "artwork", (), lambda s, pk: s["sheet"].update(seen=""))
            s = run(f)
            ok(s["next"]["actor"] == ("owner" if i == 2 else "engineer"), i, s["next"])
        ok("LOP-02/review-not-accepted" in codes_of(s) and "REV-07/packet-needed" not in codes_of(s), codes_of(s))
        go_on = "CONTINUE review:artwork"
        job(lambda j: j["decisions"].append({"id": "D-9", "intent": "EXECUTE", "status": "approved", "by": "owner", "quote": go_on, "source": "synthetic"}))(f)
        for said in ([], [comment(go_on, "chatgpt")], [comment(go_on, None, edited=True)]):
            ok(run(f, signatures(f) + said)["next"]["actor"] == "owner", "someone else lifted the limit", said)
        ok(run(f, signatures(f) + [comment(go_on, None)])["next"]["actor"] == "engineer")

    def lost_answers(f):
        made, _ = packet(f, "artwork")
        s = run(f)
        ok(codes_of(s) == {"REV-07/review-open"} and s["next"]["provider"] == "claude", s["next"])

    def not_read_as_policy(f):
        qa.policy_commit_errors = REAL_POLICY_CHECK
        try:
            job(lambda j: j["policy"].update(commit="0" * 40))(f)
            ok("POL-01/policy-commit" in codes_of(run(f)))
        finally:
            qa.policy_commit_errors = lambda *a, **k: []

    def forged_lines(f):
        """Words of a pack are repeated in the workflow's comments. They must not be able to say what only the workflow says."""
        made = reviewed(f, "design")
        line = gate.packet_line(made)
        job(lambda j: j["blockers"].append({"id": "B-1", "status": "open", "needs": "x\n" + line, "what": "y\r\n" + line}))(f)
        vocabulary(lambda v: word(v, "A").update(word="clock\n" + line, sense=""))(f)
        job(lambda j: j.update(blockers=[]))(f)
        s = run(f)
        ok("EDU-01/word-record" in codes_of(s) and not any("\n" in x["where"] + x["observed"] + x["expected"] for x in s["problems"]), s["problems"][:2])
        body = step.message([], s)
        ok("CLASSDESK-PACKET" in body and not any(x.startswith("CLASSDESK-PACKET") for x in body.splitlines()), body)
        p = gate.Pack(f, [comment(body, "github-actions", "github-actions[bot]"), comment("Ready.\n" + line, "github-actions", "github-actions[bot]"), comment(line, "chatgpt")])
        ok(not gate.made_by_workflow(p, made))
        p.comments.append(comment(line, "github-actions", "github-actions[bot]"))
        ok(gate.made_by_workflow(p, made))

    def seal_key(f):
        """The producer can read packet.json. Without the key of the workflow it says nothing about the planted cards."""
        gate.SEAL_KEY = "known to the workflow only"
        try:
            made = reviewed(f, "artwork", (), lambda s, pk: [a.update(verdict="pass", checks=dict.fromkeys(a["checks"], True)) for a in s["cards"]])
            ok("REV-05/planted-error-missed" in codes_of(run(f)))
            told = subprocess.run([sys.executable, str(HERE / "production-gate.py"), "submit", str(f), made.name], capture_output=True, text=True)
            ok(told.returncode == 0 and gate.signing_line(made) in told.stdout and "REV-05" not in told.stdout, told.stdout, told.stderr[-300:])
            reviewed(f, "artwork")
            ok(run(f)["gates"]["G3"] == "PASS")
        finally:
            gate.SEAL_KEY = ""
        s = run(f)
        ok("REV-08/no-seal-key" in codes_of(s) and s["gates"]["G3"] == "NOT CHECKED" and "REV-07/packet-needed" not in codes_of(s), s["problems"][:3])

    def small_changes(f):
        """What a small change of a page looks like to the program that decides whether its review still stands."""
        w, looks = Writer(), []
        for line, shade in (("I can read.", None), ("I can read.", None), ("I can lead.", None), ("I can read.", (200, 60, 60)), ("I can read.", (60, 60, 200))):
            w.page()
            w.text(line, 60, 700)
            w.image(Image.new("RGB", (8, 8), shade or (240, 240, 240)), 300, 300, 6, 6)
            w.done()
        w.save(f / "small.pdf")
        pdf = gate.Pdf(f / "small.pdf")
        looks = [gate.page_look(pdf, n) for n in range(1, 6)]
        ok([gate.changed(looks[0], x) for x in looks] == [False, False, True, True, True])
        ok(gate.changed(looks[3], looks[4]), "a colour changed at the same brightness")

    def every_page_is_shown(f):
        made = next((f / "review").glob("final-*"))
        contents = set(load(made, "packet.json")["contents"])
        pages_of = load(f, "build/build.json")["pageOf"]
        with_ink = [n for n in range(1, len(gate.Pdf(next((f / "build").glob("*.pdf")))) + 1) if n not in pages_of.values()]
        ok(set(pages_of) <= contents and {"pdf-01", "pdf-02"} <= contents and len(contents) == len(pages_of) + len(with_ink) - len(AF["activityBands"]), sorted(contents - set(pages_of)))

    def pilot(f):
        job(lambda j: j["policy"].update(basis="candidate", ref="origin/some-branch"))(f)
        s = run(f, signatures(f) + [comment(approval(f), None)])
        ok(s["status"] == "PILOT DONE, RULES NOT APPROVED" and codes_of(s) == {"REL-01/candidate-rules"}, s["status"], s["problems"][:2])
        ok("APPROVE" not in (f / "REPORT.md").read_text(encoding="utf-8"))

    def rewritten(f):
        s = run(f, no_history=True)
        ok("LOP-03/history-changed" in codes_of(s) and s["status"] != "READY FOR OWNER REVIEW", s["status"])

    def tenth_revision(f):
        p, root = gate.Pack(f), f / "review"
        for name in ("final-r2-01", "final-r10-01", "final-r10-02", "final-r9-11"):
            shutil.copytree(next(root.glob("final-r1-01")), root / name)
            edit(root / name, "packet.json", lambda x: x.update(id=name))
        ok([x[0]["id"] for x in gate.packets(p, "final")] == ["final-r1-01", "final-r2-01", "final-r9-11", "final-r10-01", "final-r10-02"])

    def other_work(f):
        """Work on one picture is not a failed correction of another."""
        art("clock", lambda im: im.resize((330, 310)))(f)
        run(f)
        for i in range(4):
            drawing(f / "art/files/bell.png", f"bell {i}")
            assets(lambda a: a["AS-bell"].update(depicts=f"one whole bell number {i}"))(f)
            run(f)
        mine = next(x for x in load(f, "issues.json")["issues"] if x["where"] == "AS-clock")
        ok(mine["failedCorrections"] == 0, mine)

    def strange_values(f):
        """No value of a file can stop the check without a result."""
        odd = (None, 7, True, "", [], [[]], {}, {"a": 1}, "\0", "x" * 5000, [None, 1])
        tried = 0
        for name in gate.TEXT_FILES.values():
            path = f / name
            if not path.exists():
                path.write_text('{"file": "x.pdf", "pageOf": {"A1": 1}, "manifest": "m.json"}')
            text = path.read_text(encoding="utf-8")

            def places(value, at=()):
                yield at
                for k, v in list(value.items())[:12] if isinstance(value, dict) else list(enumerate(value))[:1] if isinstance(value, list) else ():
                    yield from places(v, (*at, k))
            for at in list(places(json.loads(text)))[1:]:
                for value in random.sample(odd, 2):
                    data = json.loads(text)
                    spot = data
                    for k in at[:-1]:
                        spot = spot[k]
                    spot[at[-1]] = value
                    path.write_text(json.dumps(data))
                    s = run(f, [], write=False)
                    ok(s["status"] == "IN PRODUCTION" or s["status"] == "BLOCKED", name, at, value, s["status"])
                    ok("STA-01/cannot-be-checked" not in codes_of(s), name, at, value, s["problems"][:2])
                    tried += 1
            path.write_text(text)
        for text in ("[]", "null", '{"packId": "\\ud800"}', "[" * 100000):
            (f / "job.json").write_text(text)
            ok("STA-01/unreadable-file" in codes_of(run(f, [])), text[:20])
        ok(tried > 100, tried)

    def crash_in_a_gate(f):
        def broken(p, m):
            raise KeyError("something nobody thought of")
        s = run(f, artifact=broken)
        ok("STA-01/cannot-be-checked" in codes_of(s) and s["gates"]["G5"] == "FAIL" and not (f / "REPORT.md").exists(), s["problems"][:2])

    def picture_in_a_form(f):
        """A picture that a layout program put inside a form stands where the reader sees it."""
        w = Writer()
        w.page()
        w.image(Image.new("RGB", (40, 40), (200, 30, 30)), 100, 100, 200, 200)
        w.done()
        out = pdfium.PdfDocument.new()
        form = w.doc.page_as_xobject(0, out) if hasattr(w.doc, "page_as_xobject") else w.doc.capture_page_as_xobject(0, out)
        page, o = out.new_page(595.28, 841.89), form.as_pageobject()
        o.set_matrix(pdfium.PdfMatrix().scale(.5, .5).translate(50, 300))
        page.insert_obj(o)
        page.gen_content()
        out.save(str(f / "form.pdf"))
        seen = gate.Pdf(f / "form.pdf").page(1)
        ok(len(seen["pictures"]) == 1)
        l, t, r, b = seen["pictures"][0]["box"]
        ok(abs(l - 200) < 3 and abs(r - 400) < 3 and abs(b - (841.89 - 350) * 2) < 3, seen["pictures"][0])
        ok(seen["image"].getpixel((300, (t + b) // 2))[0] > 150 and seen["image"].getpixel((l - 6, t - 6)) == (255, 255, 255))

    def planted_page_errors(f):
        page = Image.new("RGB", (1190, 1684), "white")
        ok(gate.damaged(page, []) is None, "an empty page cannot carry a planted error")
        ImageDraw.Draw(page).text((100, 1500), "one line near the foot of the page", fill="black", font=ImageFont.load_default(40))
        ok(gate.damaged(page, []).tobytes() != page.tobytes())

    def cleaned_cut(f):
        """A cut drawing whose background was cleaned afterwards: nothing touches the edge any more, so the card asks."""
        name, whole = "AS-clock", Image.new("RGB", (900, 900), "white")
        ImageDraw.Draw(whole).ellipse((150, 150, 750, 750), fill=(70, 120, 180), outline="black", width=12)
        ok(gate.straight_sides(whole.convert("RGBA")) == [], "a round drawing has no straight side")
        l, t, r, b = gate.content_mask(whole.convert("RGBA")).getbbox()
        cut = Image.new("RGB", whole.size, "white")
        cut.paste(whole.crop((l + (r - l) // 3, t, r, b)), (150, t))
        ok("left" in gate.straight_sides(cut.convert("RGBA")), name)
        cut.save(f / "art/files/clock.png")
        shown, real_card = [], gate.make_card
        gate.make_card = lambda im, lines, *rest: shown.append(lines) or real_card(im, lines, *rest)
        try:
            gate.make_packet(gate.Pack(f), "artwork")
        finally:
            gate.make_card = real_card
        ok(any("left" in x[-1] and x[-1].startswith("LOOK AT") for x in shown if x[0].endswith(name)), name, shown[:3])

    def example_elsewhere(f):
        """The example of the homework is an item of the classwork. The reviewer decides whether that gives it away."""
        plan = load(f, "plan/pages.json")["pages"]
        item = next(x["workedExample"] for x in plan if x["id"] == "A5")
        pages(lambda g: g["A8"].update(workedExample=item))(f)
        pages(lambda g: g["A5"].update(workedExample="Example: we like to run"))(f)
        build(f, {"A5": "answered"})
        real = gate.gives_away
        p = gate.Pack(f)
        p.asides = {}
        gate.gives_away = lambda example, line: example == item and line.startswith("see a")
        try:
            gate.g5(p, ARTIFACT)
        finally:
            gate.gives_away = real
        ok([k for k in p.flags if k.startswith("flag/EXAMPLE/")] == ["flag/EXAMPLE/A8-A5-1"] and not p.problems, p.flags, p.problems[:2])

    def level_fit(f):
        """What a program can see of level fit and writing room is put to the reviewer: the space above a line is still a proposal."""
        build(f)
        clean = gate.Pack(f)
        gate.g5(clean, ARTIFACT)
        ok(not clean.problems and not clean.asides, clean.asides, clean.problems[:2])
        edit(f, "plan/pages.json", lambda v: [x.update(writingLines=7) for x in v["pages"] if x["id"] == "D5"] and None)
        build(f, {"A5": "write a sentence", "B5": "tight lines", "E1": "study page", "E6": "study line", "F1": "study page"})
        p = gate.Pack(f)
        gate.g5(p, ARTIFACT)
        ok(sorted(p.asides) == ["flag/REPEAT/E6", "flag/ROOM/B5", "flag/ROOM/D5", "flag/STUDY/E-F", "flag/WRITING/A5"] and not p.problems, p.asides, p.problems[:2])
        ok("0 of the 4 planned lines" in p.asides["flag/ROOM/B5"] or "1 of the 4 planned lines" in p.asides["flag/ROOM/B5"], p.asides["flag/ROOM/B5"])
        gate.FIT["status"]["lineSpace"] = "approved"
        try:
            p = gate.Pack(f)
            gate.g5(p, ARTIFACT)
        finally:
            gate.FIT["status"]["lineSpace"] = "proposed"
        ok(sorted(x["where"][:2] for x in p.problems if x["code"] == "BLD-05/writing-room") == ["B5", "D5"], p.problems[:3])

    def line_measure(f):
        """The space above a line, in millimetres: a dashed guide does not halve it, a box counts once, a bar is no line."""
        im = Image.new("RGB", (1191, 1684), "white")
        d = ImageDraw.Draw(im)
        d.rectangle((100, 300, 700, 330), fill="black")                             # a bar with text on it
        d.line((100, 330 + 91, 700, 330 + 91), fill="black", width=2)               # 90 pixels: 15.9 mm
        for x in range(100, 700, 24):
            d.line((x, 330 + 45, x + 12, 330 + 45), fill="black", width=2)          # its dashed guide
        d.rectangle((100, 600, 700, 700), outline="black", width=2)
        d.line((100, 60, 700, 60), fill="black", width=2)                           # the Name line
        got = [(round(mm, 1), box) for mm, box in gate.writing_lines({"image": im})]
        ok(len(got) == 2 and abs(got[0][0] - 15.9) < 0.5 and not got[0][1] and got[1][1] and abs(got[1][0] - 17.4) < 0.6, got)

    def shared_words(f):
        """Three words of the level below stop the plan, two do not. While the number was a proposal it was a question."""
        def take(count):
            def change(v):
                for i, old in enumerate(v["levels"]["F"]["words"][:count]):
                    word = v["levels"]["E"]["words"][i]
                    v["levels"]["F"]["words"][i] = dict(word, definition="What it is at level F: " + word["definition"], role=old["role"], asset=old["asset"])
            return change
        for count, faults in ((2, []), (3, ["EDU-05/shared-words"])):
            edit(f, "plan/vocabulary.json", take(count))
            p = gate.Pack(f)
            asked = [q for q in gate.questions(p, "design") if q.startswith("flag/")]
            gate.g2(p)
            found = [x["code"] for x in p.problems if x["code"].startswith("EDU")]
            ok(len(gate.shared_words(p)["E", "F"]) == count and found == faults and not asked, count, found, asked)
        gate.FIT["status"]["sharedWords"] = "proposed"
        try:
            p = gate.Pack(f)
            asked = [q for q in gate.questions(p, "design") if q.startswith("flag/")]
            gate.g2(p)
        finally:
            gate.FIT["status"]["sharedWords"] = "approved"
        ok(asked == ["flag/WORDS/E-F"] and not [x for x in p.problems if x["code"].startswith("EDU")], asked, p.problems[:3])

    def level_types(f):
        """The types of Core §7.4 are a pool: a plan inside it raises no question, a plan outside it raises one for each level, and none fails."""
        def look(**ids):
            edit(f, "plan/pages.json", lambda v: [x.update(activity=ids[x["id"]]) for x in v["pages"] if x["id"] in ids] and None)
            p = gate.Pack(f)
            asked = {q[11:]: (scope, text) for q, (scope, text) in gate.questions(p, "design").items() if q.startswith("flag/TYPES/")}
            gate.g2(p)
            return asked, [(x["code"], x["where"]) for x in p.problems if x["code"].startswith("EDU")]
        asked, faults = look()
        ok(not asked and not faults, asked, faults)
        home = AF["activityTypes"]["homework"]
        asked, faults = look(A4="WRT-18", B4=None, C7=load(f, "plan/pages.json")["pages"][[x["id"] for x in load(f, "plan/pages.json")["pages"]].index("C4")]["activity"], D7="A18")
        ok(sorted(asked) == ["A", "B", "C"] and not faults and {k: v[0] for k, v in asked.items()} == {"A": "A", "B": "B", "C": "C"}, asked, faults)
        ok("page A4 uses WRT-18" in asked["A"][1] and "page B4 names no activity" in asked["B"][1] and "is both classwork and homework" in asked["C"][1] and "A18" in home["D"], asked)
        pages_of = lambda level: [x for x in load(f, "plan/pages.json")["pages"] if x["level"] == level and x["kind"] in gate.FIT["exerciseKinds"]]
        asked, faults = look(**{e["id"]: d["activity"] for d, e in zip(pages_of("D"), pages_of("F"))})
        ok("D-F" in asked and asked["D-F"][0] == "pack" and "D-E" not in asked and not faults, asked, faults)
        asked, faults = look(A4="A99")
        ok(faults == [("EDU-01/activity", "A4")], faults)

    def types_in_core(f):
        """The check between Core §7.4 and the rules file sees a wrong name, a type in both lists, spoken homework and an unknown code."""
        core = (gate.ROOT / "docs/curriculum/WORKSHEET_CORE_PRINCIPLES.md").read_text(encoding="utf-8")
        def errors(text=core, **homework):
            scheme = json.loads(json.dumps(AF))
            scheme["activityTypes"]["homework"].update(homework)
            return " ".join(gate.qa.activity_type_errors("af-v1", scheme, text))
        ok(errors() == "", errors())
        ok("differ from" in errors(core.replace("VOC-10 Multiple Meanings, GRM-01", "VOC-10 Meanings, GRM-01")), "wrong name")
        ok("another status" in errors(core.replace("types listed here: **PROPOSED**", "types listed here: **APPROVED**")), "status")
        pool = AF["activityTypes"]["homework"]["A"]
        for change, said in ((pool + ["CT-03"], "for classwork and homework"), (pool + ["SPK-01"], "speaking type"), (pool + ["VOC-99"], "no active activity"), (pool[:3], "too few types")):
            ok(said in errors(A=change), said, errors(A=change))

    def numbers_in_core(f):
        """The table for people and the numbers for the program say the same, and both say which of them the owner approved."""
        core = (gate.ROOT / "docs/curriculum/WORKSHEET_CORE_PRINCIPLES.md").read_text(encoding="utf-8")
        table = {m[0]: (m[1].replace(" ", ""), float(m[2])) for m in re.findall(r"^\| ([A-F]) \|[^|]*\| `(\w+)` \|[^|]*\| ([\d.]+) mm \|", core, re.M)}
        ok(table == {k: (gate.FIT["mostWriting"][k], gate.FIT["lineSpaceMm"][k]) for k in LEVELS}, table)
        words, space = (gate.FIT["status"][x].upper() for x in ("sharedWords", "lineSpace"))
        ok(f"Shared words, at most {gate.FIT['sharedWordsMax']} with the level directly below: **{words}**" in core and f"at most {gate.FIT['sharedWordsMax']} words" in core, "status or number of shared words")
        ok(f"Space above a writing line: **{space}**" in core, "status of the space above a line")

    def children_in_core(f):
        """The child of each level is described once: the table of Core §4.4 and the sheet the reviewer gets say the same, and both call it a proposal."""
        core = (gate.ROOT / "docs/curriculum/WORKSHEET_CORE_PRINCIPLES.md").read_text(encoding="utf-8")
        part = core.split("### 4.4 ", 1)[1].split("\n## ", 1)[0]
        run = gate.REVIEW["childRun"]
        table = {m[0]: list(m[1:]) for m in re.findall(r"^\| ([A-F]) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", part, re.M)}
        ok(table == {k: [v[x] for x in ("assumedAge", "can", "notYet", "adult")] for k, v in run["learners"].items()} and list(table) == list(LEVELS), table)
        ok(f"descriptions below: **{run['status']['learners'].upper()}**" in part and "not a trial with real children" in part, "status, or what the run is not")
        ok(run["homework"].lower() in part.lower(), "the help at home")
        ok(all(f"`{x}`" in part for x in (*run["fields"], *run["results"])), "fields and results")

    def child_run(f):
        """Every student page asks for the run and other pages do not; a page that needs help passes and is named to the owner as a prediction."""
        made, codes = packet(f, "final", everything=True)
        blank, planned = load(made, "answers.blank.json"), {x["id"]: x["level"] for x in load(f, "plan/pages.json")["pages"]}
        pk = load(made, "packet.json")
        items = {c["card"]: next(i for i in pk["contents"] for k in ("real", "control") if gate.seal(pk["salt"], code, k, i, pk["contents"][i]) == c["seal"]) for c, code in zip(pk["cards"], codes)}
        ok(all(("child" in a) == (items[a["card"]] in planned) for a in blank["cards"]) and any("child" not in a for a in blank["cards"]), blank["cards"][:2])
        ok(all(a["child"]["who"].startswith(f"Level {planned[items[a['card']]]},") for a in blank["cards"] if "child" in a), "the wrong child")
        at_home = {x["id"] for x in load(f, "plan/pages.json")["pages"] if x["kind"] == "homework"}
        ok(at_home and all((gate.REVIEW["childRun"]["homework"] in a["child"]["who"]) == (items[a["card"]] in at_home) for a in blank["cards"] if "child" in a), "homework is done at home")
        answer(f, made, codes, change=child("B4", result="helped", trouble="does not know where to begin", help="an adult points at the first box"))
        state = run(f)
        report = (f / "REPORT.md").read_text(encoding="utf-8")
        ok(state["status"] == "READY FOR OWNER REVIEW", state["problems"][:3])
        ok("- B4 (" in report and "an adult points at the first box" in report and "실제 아이가 풀어 본 결과가 아닙니다" in report and "- A4 (" not in report, report)

    def same_text(f):
        pages(lambda g: [g[x].update(workedExample="Example: I want to read.") for x in ("D5", "E5")])(f)
        build(f, {"D5": "shared text", "E5": "shared text", "F5": "shared text"})
        p = gate.Pack(f)
        gate.g5(p, ARTIFACT)
        told = [k for k in p.flags if k.startswith("flag/SAME/")]
        ok(told == ["flag/SAME/D5-E5"], p.flags, p.problems[:2])

    def documented(f):
        text = (gate.ROOT / "docs/curriculum/PRODUCTION_PIPELINE.md").read_text(encoding="utf-8")
        source = (HERE / "production-gate.py").read_text(encoding="utf-8")
        used = {x.split("/")[0].split()[-1] for x in re.findall(r'"((?:STA|POL|DEC|SRC|RGT|EDU|ART|PDF|PLC|BLD|REV|CHG|REL|LOP)-\d\d/|FAIL  STA-\d\d/)', source)}
        told = set(re.findall(r"^\| `([A-Z]{3}-\d\d)`", text, re.M))
        ok(used == told, sorted(used ^ told))

    def relay(f):
        """The whole way through the private repository, with GitHub played by a list: nobody passes a file by hand."""
        root, name = f.parent / (f.name + "-relay"), "2026_12_W05_Synthetic_New_Year"
        git = lambda *a, at=root / "repo": subprocess.run(["git", "-c", "user.name=Agent", "-c", "user.email=agent@example.invalid", *a], cwd=at, check=True, capture_output=True, text=True).stdout
        (root / "repo").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", str(root / "hub.git")], check=True)
        git("init", "-q", "-b", "main")
        git("remote", "add", "origin", str(root / "hub.git"))
        git("checkout", "-q", "-b", "claude/pack-" + name)
        pack = root / "repo/packs" / name
        shutil.copytree(f, pack)
        hub = {"comments": [], "labels": [], "statuses": [], "marks": []}
        head = {"ref": "claude/pack-" + name, "repo": {"full_name": "o/r"}}

        def api(method, path, body=None):
            if path.endswith("/pulls/7"):
                return {"state": "open", "head": head, "labels": [{"name": x} for x in hub["labels"]]}
            if "/labels" in path:
                hub["labels"] = [x for x in hub["labels"] if x.replace(":", "%3A") != path.split("/labels/")[1]] if method == "DELETE" else hub["labels"] + body["labels"]
            elif "/comments" in path and method == "POST":
                hub["comments"].append({"user": {"login": "github-actions[bot]"}, "body": body["body"], "performed_via_github_app": None})
                hub["seen"] = list(hub["labels"])
            elif "/comments" in path:
                return hub["comments"] if path.endswith("page=1") else []
            elif "/commits/" in path:
                return [x for x in reversed(hub["marks"]) if x["sha"] == path.split("/")[4]]
            elif "/statuses/" in path:
                hub["marks"].append({"sha": path.rsplit("/", 1)[1], "creator": {"login": "github-actions[bot]"}, **body})
                if body["context"] == "classdesk/release":
                    hub["statuses"].append((path.rsplit("/", 1)[1], body["state"]))

        def turn():
            """An agent pushes; the workflow runs."""
            git("add", "-A")
            subprocess.run(["git", "-c", "user.name=Agent", "-c", "user.email=agent@example.invalid", "commit", "-qm", "work"], cwd=root / "repo", capture_output=True)
            git("push", "-q", "origin", "HEAD")
            CODES.clear()
            return step.step(api, "o/r", 7, root / "repo", ARTIFACT)

        def claude_reviews():
            made = max((pack / "review").glob("*"), key=lambda x: x.stat().st_mtime)
            answer(pack, made, list(CODES))
            hub["comments"].append(comment(gate.signing_line(made), "claude"))

        told = []
        for work, expected in ((lambda: None, "next:claude"), (claude_reviews, "next:chatgpt"), (lambda: draw_all(pack), "next:claude"), (claude_reviews, "next:chatgpt"),
                               (lambda: proof(pack), "next:claude"), (claude_reviews, "next:chatgpt"), (lambda: build(pack), "next:claude"), (claude_reviews, "next:owner")):
            work()
            s = turn()
            told.append(hub["labels"])
            ok(hub["labels"] == [expected], told, s["problems"][:2])
            ok(hub["seen"] == [expected], "an agent woken by the comment does not find its label", hub["seen"])
            ok(hub["statuses"][-1] == (git("rev-parse", "HEAD").strip(), "pending"), hub["statuses"][-1], s["stage"])
            ok(git("ls-remote", "origin", "claude/pack-" + name).split()[0] == hub["statuses"][-1][0], "the result was not pushed")
        count = len(hub["comments"])
        ok(count == 8 + 4, count)
        turn()
        ok(len(hub["comments"]) == count, "the workflow repeats itself")
        hub["comments"].append(comment(approval(pack), "chatgpt"))
        ok(turn()["status"] != "APPROVED" and hub["statuses"][-1][1] == "pending")
        hub["comments"].append(comment(approval(pack), None))
        ok(turn()["status"] == "APPROVED" and hub["labels"] == ["approved"] and hub["statuses"][-1][1] == "success", hub["labels"])
        gone = next((pack / "review").glob("design-*"))
        gone.rename(root / "gone")
        ok("LOP-03/history-changed" in codes_of(turn()))
        s = turn()          # a second run must not take the damaged version for the normal one
        ok("LOP-03/history-changed" in codes_of(s) and hub["statuses"][-1][1] == "failure", codes_of(s), hub["statuses"][-1])
        (root / "gone").rename(gone)
        ok(turn()["status"] == "APPROVED", hub["statuses"][-1])
        (pack / "art/files/link.png").symlink_to("/etc/hostname")
        try:
            turn()
            ok(False, "a link was followed")
        except SystemExit as e:
            ok("not links" in str(e))
        ok(hub["statuses"][-1][1] == "failure" and hub["labels"] == ["next:claude"] and hub["comments"][-1]["body"].startswith("**NO RESULT**"), hub["labels"], hub["statuses"][-1])
        count = len(hub["comments"])
        try:
            turn()
        except SystemExit:
            pass
        ok(len(hub["comments"]) == count, "the same failure is reported twice")
        (pack / "art/files/link.png").unlink()
        ok(turn()["status"] == "APPROVED" and hub["labels"] == ["approved"], hub["labels"])
        (pack / "job.json").rename(root / "job.json")
        try:
            turn()
            ok(False, "a pack without its job file kept its approval")
        except SystemExit as e:
            ok("job.json was removed" in str(e) and hub["statuses"][-1][1] == "failure" and "approved" not in hub["labels"], hub["labels"])
        head["ref"] = "main"
        ok(step.step(api, "o/r", 7, root / "repo", ARTIFACT) is None)
        shutil.rmtree(root)

    def real_file_check(f):
        """The repository's own PDF checker really runs here, on a PDF it was not written for: it must report, not crash."""
        s = run(f, artifact=gate.artifact_qa)
        found = [x for x in s["problems"] if x["code"].startswith("BLD-04/")]
        ok(s["stage"] == "G5" and found, s["stage"], s["problems"][:2])
        ok(("BLD-04/file-check-not-run" in codes_of(s)) == (importlib.util.find_spec("fitz") is None), found[:3])

    def private_repository(f):
        made = gate.bus(f.parent / (f.name + "-bus"))
        ok({"AGENTS.md", "README.md", ".github/workflows/gate.yml", "prompts/chatgpt-producer.md", "prompts/claude-reviewer.md", "packs/.gitkeep"} == set(made), made)
        flow = (f.parent / (f.name + "-bus") / ".github/workflows/gate.yml").read_text()
        shutil.rmtree(f.parent / (f.name + "-bus"))
        ok(COMMIT in flow and "@CLASSDESK" not in flow and not re.search(r"run:[^\n]*\$\{\{", flow), "the commit is not pinned, or event text reaches a shell")

    return [("ORCH a pack goes from plan to approval with labels alone", "plan", None, relay), ("ORCH the private repository is written with a pinned commit", "plan", None, private_repository),
            ("the repository's own PDF checker is really started", "built", None, real_file_check),
            ("one new picture is the only one reviewed again", "ready", None, one_picture_again), ("a correction changes a page it does not name", "ready", None, out_of_scope),
            ("P12 the work goes on after an interrupted conversation", "ready", None, resume), ("a state file that claims more than the files show", "plan", None, false_state),
            ("three corrections that do not work go to the owner", "drawn", None, limits), ("an issue and a review are quietly removed", "drawn", None, forgotten),
            ("a rejected picture is corrected and closed after its retest", "drawn", None, rejected_then_corrected), ("a new definition reopens only its own level", "art", None, design_per_level),
            ("a reviewer who does not get through goes to the owner", "drawn", None, review_limit),
            ("a packet without answers waits for the reviewer", "drawn", None, lost_answers), ("P01 a policy commit that does not exist", "plan", None, not_read_as_policy),
            ("words of a pack cannot pass for a line of the workflow", "plan", None, forged_lines), ("the planted cards cannot be worked out from the packet", "drawn", None, seal_key),
            ("a small change reopens the review of its page", "plan", None, small_changes), ("the reviewer sees every page that is not blank", "ready", None, every_page_is_shown),
            ("a pilot under proposed rules cannot be released", "ready", None, pilot), ("the history of the branch was rewritten", "ready", None, rewritten),
            ("the tenth revision comes after the ninth", "ready", None, tenth_revision), ("other work does not count as a failed correction", "drawn", None, other_work),
            ("odd values are reported and never stop the check", "plan", None, strange_values), ("a gate that breaks down is a failure", "ready", None, crash_in_a_gate),
            ("a picture inside a form is measured where it stands", "plan", None, picture_in_a_form), ("a planted page error can be seen", "plan", None, planted_page_errors),
            ("I a cut whose background was cleaned is pointed out to the reviewer", "drawn", None, cleaned_cut),
            ("an example that answers another page is put to the reviewer", "proof", None, example_elsewhere),
            ("the same page at two levels is put to the reviewer", "proof", None, same_text),
            ("level fit and writing room are measured in the file", "proof", None, level_fit), ("a line to write on is measured", "plan", None, line_measure),
            ("words shared by two levels are counted", "plan", None, shared_words), ("the level table in Core matches the rules", "plan", None, numbers_in_core),
            ("the child of each level in Core matches the rules", "plan", None, children_in_core), ("the owner reads where a child is expected to need help", "ready", None, child_run),
            ("activity types outside the level's list are put to the reviewer", "plan", None, level_types), ("the activity types in Core match the rules", "plan", None, types_in_core),
            ("every result code is explained in PRODUCTION_PIPELINE.md", "plan", None, documented)]


if __name__ == "__main__":
    sys.exit(main())
