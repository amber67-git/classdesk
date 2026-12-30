"""Check the real PDF and image files of a worksheet pack against its manifest.

    python3 .github/scripts/worksheet-artifact-qa.py MANIFEST.json --dir PACK_FOLDER [--json REPORT.json]
            [--approved-ref origin/main | --candidate-ref BRANCH_OR_SHA] [--previous EARLIER_MANIFEST.json ...]
    python3 .github/scripts/worksheet-artifact-qa.py --measure REFERENCE.pdf

Needs PyMuPDF and Pillow. Run it privately on the real pack: packs, scans, answer data and the
report it writes stay out of the public repository. CI runs it only on synthetic packs built by
worksheet-fixtures.py.

Three kinds of result:
  FAIL    a measured fact breaks a written rule; the pack is NOT READY
  REVIEW  the measurement is a warning sign only; a person has to look at the named page
  HUMAN   questions no measurement answers (meaning, teaching fit, what a picture shows)
A run without FAIL is not a release: every REVIEW and HUMAN line still needs a recorded answer.
The BASIS line says whose rules were applied: the approved main (--approved-ref), a candidate
branch before its merge (--candidate-ref, a pilot: never a release decision), or not verified.
The EVIDENCE lines put the two side by side for every check: what the files showed, and what a
person recorded in the manifest.

--measure reads the fonts, sizes, colours, margins and line distances out of one PDF. It is how
the style tokens of an owner-approved reference are measured instead of guessed.
"""
import argparse
import collections
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import secrets
import sys
from pathlib import Path

import fitz
from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


qa = load("worksheet-qa")
fitz.TOOLS.mupdf_display_errors(False)      # a damaged file is reported as a result, not as console noise
RULES, ART, PACK, PLAN = qa.RULES, qa.RULES["artifact"], qa.RULES["completePack"], qa.RULES["vocabularyPlan"]
ROLE_LABELS = RULES["roleLabels"]["phrases"]    # Core §4.2: instructional roles are private; these phrases never stand on a student page

# What no file measurement can decide. Printed with every run so that a green run is never read as approval.
HUMAN = [
    ("SRC-01", "Every book word and book question is in the real book text."),
    ("VOC-01", "The core words are distinct in meaning; near-synonyms are not counted as two targets."),
    ("VOC-02", "Each picture shows the taught sense of its word and is clear at print size."),
    ("VOC-03", "Each question has one defensible answer; the taught sense and part of speech match; no language or fact error."),
    ("LVL-01", "Difficulty rises from level to level (A/B, C, D/E, or A to F) and suits the learner's age; each level was compared with its recent packs, and the roles, rationales and expected "
               "outcomes of the vocabulary plan agree with the exported pages."),
    ("HW-01", "Each homework page is substantive, usable at home, and not a copy of classwork."),
    ("PARA-01", "Paragraph writing, when assigned, is organized for the level: A/B oral, drawn or labelled with supported sentences; C guided topic sentence, details and closing; D/E planned, drafted and revised. In an A–F pack no paragraph is asked for before D (Core §4.3)."),
    ("TYPO-01", "Page balance and page breaks are sound; nothing looks squeezed to fit."),
    ("HWS-01", "Writing room fits the expected answer length and realistic child handwriting at the print size; question text is clear of the writing lines."),
    ("TPL-01", "Every text role has the size, spacing and position of the owner-approved template, the same as in earlier weeks."),
    ("HDR-01", "The topic header is small and unobtrusive and reads as this week's topic."),
    ("IMG-01", "No neighbouring fragments, clipped faces or limbs, confusing or frightening scenes; one art direction across the pack; the rendered pages were compared "
               "side by side with the approved reference and keep its illustration quality and style."),
    ("AST-01", "The illustration plan was made before layout and covers everything the pack teaches; every picture is finished artwork that was inspected on its own before "
               "the pages were built; defective pictures were regenerated, not rescued by cropping."),
    ("MODE-01", "Colour on activity material serves the activity; the standard learning pages were not made colourful to match."),
    ("CUT-01", "A printed duplex proof: cut-outs have a clean back and the menu folds the right way."),
    ("ACT-01", "No duplicated common activity; speaking cards kept only with a real interactive purpose."),
    ("VAR-01", "Different IDs really are different learning operations; speaking produces real language output."),
    ("NEWS-01", "Speakers sit under their real position; source is attributed; no unsupported quotation."),
    ("RP-01", "Order and bill wording and arithmetic agree; stickers fit at 100% print scale."),
    ("REG-01", "Approved pages and assets that should be unchanged are unchanged."),
    ("PDF-02", "Complete pack only: the Teacher Guide and the answers are right and sufficient; its print table, the bookmarks and every print range were tried on the final file; "
               "no teacher page and no Parent Note reaches a student."),
]
# Checks with a measured part. For the others the files can show nothing, so the automated column says NOT CHECKED
# (TPL-01 and SRC-01 are measured only when earlier manifests or an approved branch are given).
AUTOMATED = ("VOC-01", "VOC-02", "VOC-03", "HW-01", "HW-02", "TYPO-01", "HDR-01", "IMG-01", "AST-01", "MODE-01", "CUT-01", "VAR-01", "PDF-01", "PDF-02")


class Report:
    def __init__(self):
        self.fail, self.review, self.info, self.evidence = [], [], [], []
        self.checked = set()        # checks whose measurements ran on every page; nothing else may be shown as PASS
        self.incomplete = False     # a page could not be read, so no page-level check covered the whole pack
        self.basis = {"kind": "not-verified"}      # whose rules the run was checked against

    def f(self, code, where, msg):
        self.fail.append({"code": code, "where": where, "message": msg})

    def r(self, code, where, msg):
        self.review.append({"code": code, "where": where, "message": msg})

    def codes(self):
        return {x["code"] for x in self.fail}


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"_+", " ", str(s).replace("’", "'"))).strip().casefold()


def has_word(text, word):
    return re.search(r"(?<![A-Za-z])" + re.escape(norm(word)) + r"(?![A-Za-z])", text) is not None


def rgb(value):
    if isinstance(value, str):
        value = int(value.lstrip("#"), 16)
    return (value >> 16) & 255, (value >> 8) & 255, value & 255


def near(a, b):
    return max(abs(x - y) for x, y in zip(rgb(a), rgb(b))) <= ART["colorTolerance"]


def family(font):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^[A-Z]{6}\+", "", font).casefold())


def area(r):
    return max(0.0, r.x1 - r.x0) * max(0.0, r.y1 - r.y0)


def share(a, b):
    """How much of rectangle a lies inside rectangle b."""
    return area(a & b) / area(a) if area(a) and a.intersects(b) else 0.0


def flat(image):
    """Any image as RGB on white."""
    if image.mode == "RGB":
        return image
    image = image.convert("RGBA")
    out = Image.new("RGBA", image.size, (255, 255, 255, 255))
    out.alpha_composite(image)
    return out.convert("RGB")


def fingerprint(image):
    """A 12×12 colour thumbnail: survives recompression, differs between different pictures."""
    return [v for px in flat(image).resize((12, 12), Image.LANCZOS).getdata() for v in px]


def same_picture(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a) <= ART["assetMatchDistance"]


def embedded(doc, xref):
    info = doc.extract_image(xref)
    pix = fitz.Pixmap(doc, xref)
    if pix.colorspace is not None and pix.colorspace.n > 3:      # CMYK
        pix = fitz.Pixmap(fitz.csRGB, pix)
    if info.get("smask") and not pix.alpha:
        pix = fitz.Pixmap(pix, fitz.Pixmap(doc, info["smask"]))
    return flat(Image.open(io.BytesIO(pix.tobytes("png"))))


CORE_ASSET = ("VOC-02/asset-missing", "VOC-02/asset-broken", "VOC-02/asset-blank")
EXTRA_ASSET = ("AST-01/asset-missing", "AST-01/asset-broken", "AST-01/asset-blank")


def check_asset(rep, root, level, word, cache, codes=CORE_ASSET):
    missing, broken, blank = codes
    rel = word.get("asset", "")
    where = f"{level} · {word.get('word')} · {rel}"
    path = (root / rel).resolve()
    if Path(rel).is_absolute() or root.resolve() not in path.parents:
        return rep.f(missing, where, "illustration must be a file inside the pack folder")
    if rel in cache:
        return cache[rel]
    cache[rel] = None
    if not path.is_file():
        return rep.f(missing, where, "illustration file not found")
    try:
        with Image.open(path) as probe:
            probe.verify()
        image = Image.open(path)
        image.load()
    except Exception as e:
        return rep.f(broken, where, f"illustration cannot be read ({type(e).__name__})")
    rgba = image.convert("RGBA")
    solid = flat(rgba)
    if max(hi - lo for lo, hi in solid.getextrema()) < 12:
        return rep.f(blank, where, "illustration is a single flat colour")
    w, h = rgba.size
    border = [rgba.getpixel((x, y)) for x in range(w) for y in (0, h - 1)] + [rgba.getpixel((x, y)) for y in range(h) for x in (0, w - 1)]
    inked = sum(1 for r, g, b, a in border if a > 16 and min(r, g, b) < 235)
    if inked / len(border) > ART["assetEdgeShare"]:
        rep.f("IMG-01/asset-edge", where, "artwork touches the edge of the image: no white margin, likely cropped")
    cache[rel] = fingerprint(solid)
    return cache[rel]


def check_bookmarks(rep, name, doc, manifest):
    """Complete pack: every print segment has a PDF bookmark of its name that opens on its first page."""
    try:
        toc = [(norm(row[1]), row[2]) for row in doc.get_toc(simple=True)]
    except Exception:
        toc = []
    for s in manifest["printSegments"]:
        where, first = f"{name} · {s['id']}", s["range"][0]
        targets = [page for title, page in toc if title == norm(s["bookmark"])]
        if not targets:
            rep.f("PDF-02/bookmark-missing", where, f"the PDF has no bookmark “{s['bookmark']}”")
        elif first not in targets:
            rep.f("PDF-02/bookmark-stale", where, f"bookmark “{s['bookmark']}” opens p.{targets[0]}; its print segment starts on p.{first}")


def range_printed(text, first, last):
    """Is this page range written out in the text: 9–14, 9-14, 9 to 14; a single page as the bare number."""
    if first == last:
        return re.search(rf"(?<!\d){first}(?!\d)", text) is not None
    return re.search(rf"(?<!\d){first}\s*(?:[-–—~]|to)\s*{last}(?!\d)", text) is not None


def check_print_table(rep, name, manifest, guide):
    """Complete pack: the Teacher Guide prints the final page range of every print segment. The table's own
    wording is free, so a range that is not found is a line for a person, not a failure."""
    for s in manifest["printSegments"]:
        first, last = s["range"]
        if not range_printed(guide, first, last):
            rep.r("PDF-02/print-table-range-not-found", f"{name} · {s['id']}", f"the Teacher Guide does not show pages {first}–{last} for “{s['bookmark']}”; "
                  "confirm its print table against the final file")


def check_pdf(rep, root, f, pages, manifest, state):
    name = f["name"]
    path = root / name
    if not path.is_file():
        return rep.f("PDF-02/file-missing", name, "file not found in the pack folder")
    try:
        data = path.read_bytes()
    except OSError as e:
        return rep.f("PDF-01/open", name, f"file cannot be read ({type(e).__name__})")
    if hashlib.sha256(data).hexdigest() != f.get("sha256"):
        rep.f("PDF-02/sha256", name, "file is not the one recorded in the manifest (SHA-256 differs)")
    try:
        if not data.startswith(b"%PDF-"):
            raise ValueError("not a PDF header")
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as e:
        return rep.f("PDF-01/open", name, f"file cannot be opened as a PDF ({type(e).__name__})")
    if doc.is_repaired or b"%%EOF" not in data[-1024:]:
        rep.f("PDF-01/damaged", name, "file is damaged or cut short; the reader had to repair it")
    if doc.needs_pass or doc.is_encrypted:
        return rep.f("PDF-01/open", name, "file is password protected")
    if doc.page_count != f.get("pages") or doc.page_count != len(pages):
        return rep.f("PDF-02/page-count", name, f"PDF has {doc.page_count} pages; manifest says {f.get('pages')}")
    complete = qa.schema(manifest) == 2
    if complete:
        check_bookmarks(rep, name, doc, manifest)
    markers = {k: [norm(x) for x in PACK[k]] for k in ("teacherMarkers", "parentNoteMarkers")}
    guide, copies = [], {}          # text of the Teacher Guide pages; where each page image was already seen

    labels = {k: RULES["labels"][k] for k in ("homework", "classwork")}
    label_at = {k: re.compile(r"(?<![A-Za-z])" + re.escape(v) + r"(?![A-Za-z])") for k, v in labels.items()}
    # "Name: ____" or "Name ____" in the header; "Name the animals" is an instruction, not the field.
    field_at = {k: re.compile(r"(?<![A-Za-z])" + re.escape(RULES["labels"][k]) + r"\s*[:_]") for k in ("name", "date")}
    topic, head = norm(manifest.get("topic", "")), RULES["topicHeader"]
    tokens = [(family(t["font"]), float(t["size"]), t["color"]) for t in manifest.get("styleTokens", [])]
    label_styles = {k: set() for k in labels}
    digests, decoded = {}, {}        # decoded: one picture is usually placed on several pages
    base_w, base_h = ART["pageSizePt"]
    edge = ART["reviewEdgeMarginPt"]
    for n, (page, decl) in enumerate(zip(doc, pages), 1):
        where = f"{name} p.{n}"
        kind, purpose = decl.get("kind"), decl.get("purpose", "other")
        allow = set(decl.get("allow", []))
        # Complete pack: a page of the Teacher Guide or of an answer key is for the teacher only. The header,
        # Name and Date and colour-mode rules are rules of student pages and are not applied to it.
        section = decl.get("section") if complete else None
        teacher = section in qa.TEACHER_SECTIONS
        # Split pack: the Teacher Guide is its own file (the _Teacher_Guide name of the file name rule). Its pages may
        # print the instructional role labels; every other rule is applied to it as before.
        teacher_file = not complete and str(name).endswith("_Teacher_Guide.pdf")

        def bad(code, msg, allow=allow, where=where, reason=decl.get("allowReason")):
            # A page-level exception recorded in the manifest turns a failure into a line a person must confirm.
            # The page's own values are bound here, because the header comparison calls this after the loop.
            if code in allow:
                rep.r(code, where, f"{msg} — exception in the manifest: {reason}")
            else:
                rep.f(code, where, msg)

        want = (base_h, base_w) if decl.get("orientation") == "landscape" else (base_w, base_h)
        if max(abs(page.rect.width - want[0]), abs(page.rect.height - want[1])) > ART["pageSizeTolerancePt"]:
            bad("PDF-01/page-size", f"page is {page.rect.width:.0f}×{page.rect.height:.0f} pt, expected {want[0]:.0f}×{want[1]:.0f} (A4 {decl.get('orientation', 'portrait')})")
        # Text, pictures and shapes are reported in the page's own unrotated space, so the paper
        # they are compared with is the unrotated page too. page.rect is the page as it is viewed.
        paper = fitz.Rect(0, 0, page.cropbox.width, page.cropbox.height)
        try:
            gray = page.get_pixmap(dpi=36, colorspace=fitz.csGRAY)
            # Unclipped: by default text that lies wholly outside the page is not returned at all.
            found = [(fitz.Rect(l["bbox"]), [s for s in l["spans"] if s["text"].strip()])
                     for b in page.get_text("dict", clip=fitz.INFINITE_RECT(), flags=fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
                     for l in b.get("lines", []) if any(s["text"].strip() for s in l["spans"])]
            lines = [x for x in found if paper.intersects(x[0])]
            log = page.get_bboxlog()
            images = page.get_image_info(xrefs=True)
            drawings = page.get_drawings()
        except Exception as e:
            rep.f("PDF-01/render", where, f"page cannot be rendered ({type(e).__name__})")
            rep.incomplete = True               # none of this page's checks ran
            continue
        for box, spans in found:
            if not paper.intersects(box):
                bad("TYPO-01/text-off-page", "text lies outside the page: “%s”" % norm(" ".join(s["text"] for s in spans))[:40])
        white = min(gray.samples) >= ART["blankWhiteLevel"]
        if kind == "blank":
            # Blank means nothing a person could see or a printer could print: no text at all (not even
            # white or hidden text), no picture, and a white rendering fine enough to show a hairline.
            fine = page.get_pixmap(dpi=100, colorspace=fitz.csGRAY)
            if lines or images or page.get_text().strip() or min(fine.samples) < ART["blankWhiteLevel"]:
                rep.f("CUT-01/blank-not-blank", where, "declared blank page carries text, artwork or marks")
            continue
        if white and not lines and not images:
            rep.f("PDF-01/empty-page", where, f"declared {kind} page is empty")
            rep.incomplete = True               # its header, colours and text were not measured: no page-level check may show PASS
            continue
        # A complete pack is never printed as one duplex job (teacher pages lie between the student ranges),
        # and its manifest already requires the cut-out on an odd page of its own print segment.
        if kind == "cutout" and n % 2 == 0 and not complete:
            rep.r("CUT-01/global-parity", where, "cut-out sheet sits on an even page of the whole file: print by the segment ranges, not the whole file")
        digest = hashlib.sha256(gray.samples).hexdigest()
        # A page is for the levels it names, with `level` or with `levels` when levels share it. The same page twice
        # for one level is a repeated homework page; the same page in two different levels is for a person.
        own = set(qa.page_levels(decl))
        twin = next((m for m, theirs in digests.get(digest, []) if own & theirs), None)
        if purpose == "homework" and twin is not None:
            rep.f("HW-01/duplicate-page", where, f"homework page is identical to p.{twin}; a repeated page does not count")
        elif digest in digests and purpose in ("homework", "classwork"):
            rep.r("LVL-01/same-page-in-two-levels", where, f"page is identical to p.{digests[digest][0][0]} of another level")
        digests.setdefault(digest, []).append((n, own))
        raw = " ".join(s["text"] for _, spans in lines for s in spans)
        if not teacher and not teacher_file:
            # Only printed wording can be measured. Roles shown by colour, a badge or a separate group are a person's review.
            role = next((x for x in ROLE_LABELS if has_word(norm(raw), x)), None)
            if role is not None:
                bad("VOC-01/role-label-on-student-page", f"the page prints the instructional role label “{role}”; Core, Topic and Challenge are teacher-only (Core §4.2)")
        if complete:
            whole_text = norm(raw)
            for m, was_teacher, segment, shared in copies.get(digest, []):
                if was_teacher != teacher:
                    bad("VOC-03/teacher-content-on-student-page", f"this page is identical to p.{m}, and only one of the two is a teacher-only page")
                elif segment != decl["segment"] and (shared or section == "activity" or kind == "cutout"):
                    bad("ACT-01/shared-page-duplicated", f"shared activity material is printed again: identical to p.{m} of another print segment")
            copies.setdefault(digest, []).append((n, teacher, decl["segment"], section == "activity" or kind == "cutout"))
            said = next((x for x in markers["teacherMarkers"] if has_word(whole_text, x)), None)
            if teacher and said is None:
                rep.r("PDF-02/teacher-page-not-marked", where, "teacher-only page carries none of the labels " + ", ".join(PACK["teacherMarkers"])
                      + "; confirm it cannot be mistaken for a student page")
            elif not teacher and said is not None:
                bad("VOC-03/teacher-content-on-student-page", f"a page of a student print range carries the teacher label “{said}”")
            if any(norm(" ".join(s["text"] for s in spans)).startswith(x) for _, spans in lines for x in markers["parentNoteMarkers"]):
                bad("PDF-02/parent-note-in-pdf", "a Parent Note is inside the PDF; it is a separate message, never a section of the pack")
            if section == "teacher-guide":
                guide.append(whole_text)
        mode = decl.get("mode", "standard")
        # Positions are judged as the reader sees the page. A page saved turned keeps its text and
        # pictures in the stored space; this turns a box or a point into the page as displayed.
        turn, view = page.rotation_matrix, page.rect

        def shown(box):
            return fitz.Rect(box) * turn

        def at(span):
            return fitz.Point(span["origin"]) * turn

        # Weekly topic header: the smallest line in the top band that carries the topic.
        band = view.height * head["topBandShare"]
        in_band = [x for x in lines if shown(x[0]).y1 <= band]
        header = min((x for x in in_band if topic and has_word(norm(" ".join(s["text"] for s in x[1])), topic)),
                     key=lambda x: (min(s["size"] for s in x[1]), x[0].y0), default=None)
        learning = kind == "normal" and purpose in head["requiredOnPurposes"]
        band_text = norm(" ".join(s["text"] for _, spans in in_band for s in spans))

        def ruled(span):
            # A label followed by a drawn writing line instead of typed underscores: a thin rule that
            # starts just after the word, on its baseline.
            end, base = shown(span["bbox"]).x1, at(span).y
            return any(r.height <= 2 and r.width >= 20 and abs(r.y1 - base) <= 4 and -2 <= r.x0 - end <= 40
                       for r in (shown(d["rect"]) for d in drawings))

        def field(k):
            word = RULES["labels"][k].casefold()
            return next((s for _, spans in in_band for s in spans
                         if field_at[k].search(s["text"]) or (norm(s["text"]).rstrip(": ") == word and ruled(s))), None)

        def unread_mark():
            # Something printed wholly inside the header band that is not readable text: a picture, or filled
            # shapes such as letters saved as outlines. A thin rule (a writing line, a divider) is not that.
            def there(box):
                box = shown(box)
                return box.y1 <= band and min(box.width, box.height) > 2
            return any(there(im["bbox"]) for im in images) or any(
                isinstance(d.get("fill"), (tuple, list)) and min(d["fill"]) < 0.9 and there(d["rect"]) for d in drawings)

        unread = "the header band holds a picture or outlined shapes instead of readable text, so %s could not be recognised; a person confirms it before final approval"
        if learning and not lines:
            # Outlined or scanned: there is no text to read, so nothing can be said either way.
            rep.r("HDR-01/header-not-readable", where, "the page has no readable text (outlined or scanned), so the weekly topic and the Name and Date line could not be recognised; "
                  "a person confirms both before final approval")
        elif learning:
            if header is not None:
                first = header[1][0]
                state["headers"].append((bad, (round(view.width), round(view.height)), (family(first["font"]), round(first["size"], 1)), tuple(at(first))))
            elif has_word(band_text, topic) or any(has_word(band_text, w) for w in ([w for w in topic.split() if len(w) >= 4] or topic.split())):
                # Part of the topic is there, or it runs over two lines: recognition is uncertain, so a person decides.
                rep.r("HDR-01/topic-uncertain", where, f"the header band carries part of the weekly topic “{manifest.get('topic')}” but not the topic on one line; "
                      "confirm the header, or correct it, before final approval")
            elif unread_mark():
                # The body can be read, but the header may be the part that was saved as outlines or as a picture.
                rep.r("HDR-01/header-not-readable", where, unread % f"the weekly topic “{manifest.get('topic')}”")
            else:
                bad("HDR-01/topic-missing", f"the weekly topic “{manifest.get('topic')}” is not in the header band of this learning page")
            fields = {k: field(k) for k in field_at}
            if fields["name"] is not None and fields["date"] is not None:
                a, b = fields["name"], fields["date"]
                middle = (min(shown(a["bbox"]).x0, shown(b["bbox"]).x0) + max(shown(a["bbox"]).x1, shown(b["bbox"]).x1)) / 2
                if abs(at(a).y - at(b).y) > ART["headerPositionTolerancePt"]:
                    bad("HDR-01/name-date-line", "Name and Date are on two different lines")
                elif middle <= view.width / 2:
                    bad("HDR-01/name-date-line", "the Name and Date line is not at the upper right")
            else:
                # Really missing, or only not recognised? A trace of the field (the bare word in the header band,
                # or the field printed lower on the page) means the second: a person decides. No trace at all is a failure.
                below = " ".join(s["text"] for box, spans in lines if shown(box).y1 > band for s in spans)
                missing = [k for k in field_at if fields[k] is None]
                if all(has_word(band_text, RULES["labels"][k]) or field_at[k].search(below) for k in missing):
                    rep.r("HDR-01/name-date-uncertain", where, " and ".join(RULES["labels"][k] for k in missing) + " not recognised as a field in the header band, although the word is on the page; "
                          "confirm the line follows the template, or correct it, before final approval")
                elif unread_mark():
                    rep.r("HDR-01/header-not-readable", where, unread % ("the " + " and ".join(RULES["labels"][k] for k in missing) + " field"))
                else:
                    bad("HDR-01/name-date-missing", "this learning page has no " + " and no ".join(RULES["labels"][k] for k in missing) + " field")
        else:
            if purpose in head["reviewOnPurposes"] and header is None:
                # The topic somewhere in the body is not a header. Also for a page whose purpose was left out ("other").
                rep.r("HDR-01/topic-not-on-activity-page", where, f"{purpose} page does not carry the weekly topic in its header band; correct only for a standalone prop or booklet panel")
            if kind == "normal" and purpose != "activity" and not teacher:
                # An ordinary page that is neither a learning page nor activity material: nothing above measured it.
                rep.r("HDR-01/page-purpose-not-stated", where, "an ordinary page without a stated purpose: its header place and its Name and Date line were not measured; "
                      "state the purpose, or confirm it is not a learning page")

        # The header repeats the topic on every page, and the topic is often a taught word (Wolf): the
        # page text used for word and answer checks leaves the header line out.
        body = [x for x in lines if x is not header]
        text = norm(" ".join(s["text"] for _, spans in body for s in spans))
        state["text"][(name, n)] = text
        state["spans"][(name, n)] = [(norm(s["text"]), shown(s["bbox"])) for _, spans in body for s in spans]

        # Design mode: a standard learning page is black-and-white apart from pictures and the homework red.
        if mode == "standard" and not teacher:
            def plain(c):
                return max(c) - min(c) <= ART["greyTolerance"] or (purpose == "homework" and max(abs(x - y) for x, y in zip(c, rgb(RULES["homeworkColor"]))) <= ART["colorTolerance"])
            inks = [(rgb(s["color"]), "text “%s”" % s["text"].strip()[:30]) for _, spans in lines for s in spans]
            inks += [(tuple(round(v * 255) for v in c), "a line or shape") for d in drawings for c in (d.get("color"), d.get("fill")) if c is not None and len(c) == 3]
            loud = next(((c, what) for c, what in inks if not plain(c)), None)
            if loud:
                bad("MODE-01/color-on-standard-page", "%s is #%02X%02X%02X on a standard learning page; only pictures and the homework red may be coloured" % (loud[1], *loud[0]))
        elif learning:
            # Colour is not measured on these pages, so the declaration itself goes to a person.
            rep.r("MODE-01/non-standard-mode-on-learning-page", where, f"a {purpose} page is declared {mode} material, so its colours were not measured; "
                  + ("confirm the only colour is the pale position blocks" + (", apart from the red HOMEWORK label and title" if purpose == "homework" else "") if mode == "newspaper" else "confirm it is not a standard learning page"))
        if "\x00" in raw or "\ufffd" in raw:
            bad("PDF-01/missing-glyph", "text contains a character its font cannot draw (prints as an empty box)")
        for font in page.get_fonts(full=True):
            if font[1] == "n/a":
                bad("PDF-01/font-not-embedded", f"font {font[3]} is not embedded; another printer may substitute it")

        # Style tokens, page bounds, labels, title.
        odd, has_label, has_title = {}, False, False
        title = norm(decl.get("title", ""))
        for box, spans in lines:
            line_raw = " ".join(s["text"] for s in spans)
            line_text = norm(line_raw)
            # The title line is the line that is the title, alone or right after the label.
            is_title = bool(title) and (line_text == title or (title in line_text and label_at["homework"].search(line_raw) is not None))
            if len({round(s["size"], 1) for s in spans}) > 1:
                rep.r("TYPO-01/mixed-sizes-in-line", where, f"one line mixes font sizes: “{line_text[:40]}”")
            for s in spans:
                style = (family(s["font"]), s["size"], s["color"])
                if not any(style[0] == t[0] and abs(style[1] - t[1]) <= ART["fontSizeTolerancePt"] and near(style[2], t[2]) for t in tokens):
                    odd.setdefault((s["font"], round(s["size"], 1), "#%06X" % s["color"]), s["text"].strip()[:30])
                # A label stands at the start of its line ("HOMEWORK", "HOMEWORK  Title") or alone at its
                # end ("Title        HOMEWORK"). The same word inside a sentence is not a label, also
                # when it is set in another weight and so arrives as a piece of text of its own.
                is_label = {key: (s is spans[0] and label_at[key].match(s["text"].lstrip()) is not None)
                                 or (s is spans[-1] and s["text"].strip() == word and line_text.endswith(title + " " + norm(word)) and bool(title))
                            for key, word in labels.items()}
                for key in labels:
                    if is_label[key]:
                        label_styles[key].add((family(s["font"]), round(s["size"], 1)))
                if is_label["homework"]:
                    has_label = True
                    if purpose != "homework":
                        bad("HW-02/homework-label-unexpected", "page carries the HOMEWORK label but is not declared homework")
                    elif not near(s["color"], RULES["homeworkColor"]):
                        bad("HW-02/homework-label-color", f"HOMEWORK label is #{s['color']:06X}, not {RULES['homeworkColor']}")
                if is_label["classwork"]:
                    if purpose == "homework":
                        bad("HW-02/classwork-label-unexpected", "homework page carries the CLASSWORK label")
                    if not near(s["color"], RULES["classworkColor"]):
                        bad("HW-02/classwork-label-color", f"CLASSWORK label is #{s['color']:06X}, not {RULES['classworkColor']}")
                part = norm(s["text"])
                if purpose == "homework" and is_title and (part in title or title in part):
                    has_title = True
                    if not near(s["color"], RULES["homeworkColor"]):
                        bad("HW-02/homework-title-color", f"homework title is #{s['color']:06X}, not {RULES['homeworkColor']}")
            if not paper.contains(box + (0.5, 0.5, -0.5, -0.5)):
                bad("TYPO-01/text-off-page", f"text runs off the page: “{line_text[:40]}”")
            elif not (paper + (edge, edge, -edge, -edge)).contains(box):
                rep.r("TYPO-01/text-near-edge", where, f"text within {edge} pt of the paper edge; a printer may cut it: “{line_text[:40]}”")
        for (font, size, color), sample in odd.items():
            bad("TYPO-01/style-token", f"text in {font} {size} pt {color} matches no declared style token: “{sample}”")
        if purpose == "homework":
            if not has_label:
                bad("HW-02/homework-label-missing", "declared homework page has no HOMEWORK label")
            if not has_title:
                bad("HW-02/homework-title-missing", "homework title from the manifest is not on the page")

        # Collisions: text on text, text across a box edge, text under a later shape.
        def core(b):
            return fitz.Rect(b.x0, b.y0 + b.height * 0.2, b.x1, b.y1 - b.height * 0.2)

        tight = [core(b) for b, _ in lines]
        words = [core(fitz.Rect(s["bbox"])) for _, spans in lines for s in spans]
        if any(max(share(a, b), share(b, a)) > ART["textOverlapShare"] for i, a in enumerate(tight) for b in tight[i + 1:]):
            bad("TYPO-01/text-overlap", "two lines of text overlap")
        boxes = [fitz.Rect(it[1]) for d in drawings for it in d["items"] if it[0] == "re" and d.get("color") is not None]
        if any(min(box.width, box.height) >= 8 and share(a, box) > ART["boxOverflowShare"] and not (box + (-1, -1, 1, 1)).contains(a)
               for a in words for box in boxes):
            bad("TYPO-01/box-overflow", "text crosses the border of its box")
        for i, (kind_, bbox) in enumerate(log):
            if kind_ in ("fill-text", "stroke-text") and any(
                    later in ("fill-path", "fill-image", "fill-shade") and share(fitz.Rect(bbox), fitz.Rect(lb)) > 0.3 for later, lb in log[i + 1:]):
                bad("TYPO-01/text-covered", "a shape or picture is drawn on top of text")
                break

        # Pictures as placed on the page.
        prints, placed = [], []
        for im in images:
            box = fitz.Rect(im["bbox"])
            a, b, c, d = im["transform"][:4]
            sx, sy = math.hypot(a, b), math.hypot(c, d)
            if min(sx, sy, im["width"], im["height"]) <= 0:
                bad("PDF-01/image-broken", "picture has no size")
                continue
            if not paper.contains(box + (0.5, 0.5, -0.5, -0.5)):
                bad("IMG-01/off-page", "picture runs off the page")
                continue
            if abs((sx / sy) / (im["width"] / im["height"]) - 1) > ART["imageAspectTolerance"]:
                bad("IMG-01/aspect", f"picture is stretched: drawn {sx:.0f}×{sy:.0f} pt from {im['width']}×{im['height']} px")
            if im["width"] / (sx / 72) < ART["reviewBelowPpi"]:
                rep.r("IMG-01/low-ppi", where, f"picture prints at {im['width'] / (sx / 72):.0f} ppi (target {ART['reviewBelowPpi']})")
            if any(share(t, box) > ART["textOnImageShare"] for t in words):
                bad("TYPO-01/text-on-image", "text lies on top of a picture")
            if not im.get("xref"):
                rep.r("IMG-01/inline-image", where, "inline picture: cropping was not measured")
                rep.r("AST-01/picture-not-identified", where, "inline picture: it could not be compared with the illustration plan, so whether it is a planned picture was not measured")
                continue
            try:
                if im["xref"] not in decoded:
                    source = embedded(doc, im["xref"])
                    decoded[im["xref"]] = (fingerprint(source), source.convert("L").resize((64, 64), Image.LANCZOS))
                mark, thumb = decoded[im["xref"]]
            except Exception as e:
                bad("PDF-01/image-broken", f"embedded picture cannot be decoded ({type(e).__name__})")
                continue
            prints.append(mark)
            placed.append((mark, shown(box)))
            if abs(b) < 1e-3 and abs(c) < 1e-3 and a > 0 and d > 0 and page.rotation == 0:
                seen = page.get_pixmap(clip=box, dpi=72, colorspace=fitz.csGRAY)
                seen = Image.frombytes("L", (seen.width, seen.height), seen.samples).resize((64, 64), Image.LANCZOS)
                diff = ImageChops.difference(seen, thumb)
                if sum(1 for p in diff.getdata() if p > 60) / 4096 > ART["hiddenImageShare"]:
                    bad("IMG-01/clipped-or-covered", "part of a picture is hidden: clipped by a frame or covered by another object")
            else:
                rep.r("IMG-01/rotated", where, "rotated picture or rotated page: cropping was not measured")
        state["images"][(name, n)] = prints
        state["placed"][(name, n)] = placed
    for key, styles in label_styles.items():
        if len(styles) > 1:
            rep.f("TYPO-01/label-inconsistent", name, f"the {labels[key]} label is set in {len(styles)} different fonts or sizes")
    if complete:
        check_print_table(rep, name, manifest, " ".join(guide))
    return doc.page_count


def key_levels(segment, page=None):
    """The levels an answer-key page is the key of: its own when it names them (the manifest requires that
    in a segment several levels share), else the one level of its segment."""
    own = qa.page_levels(page) if page else []
    return own or (segment["levels"] if isinstance(segment.get("levels"), list) else [segment.get("level")])


def check_levels(rep, root, manifest, layout, state):
    main = qa.worksheet_file(manifest)
    assets = {}
    senses = {}
    layouts = qa.scheme(manifest)["vocabularyStudyLayout"]
    open_levels = [k for k in qa.tiers(manifest) if k not in layouts]
    if open_levels:
        rep.info.append(f"study layout · not decided for {', '.join(open_levels)} of the level scheme {qa.scheme_id(manifest)}: where the picture stands beside its word was not measured there; a person checks it")
    for level in qa.tiers(manifest):
        d = manifest["levels"][level]
        pages = [(n, p) for n, p in enumerate(layout.get(main, []), 1) if level in qa.page_levels(p)]       # also a page shared by levels
        prints = {}
        used = {}
        for w in d["coreWords"]:
            prints[norm(w["word"])] = check_asset(rep, root, level, w, assets)
            same = str((root / w["asset"]).resolve())          # art/x.png and art/./x.png are one file
            if same in used:
                rep.f("VOC-02/asset-reused", f"{level} · {w['word']}", f"same illustration file as “{used[same]}”")
            used.setdefault(same, w["word"])
            if senses.setdefault(norm(w["word"]), w["asset"]) != w["asset"]:
                rep.r("VOC-02/asset-differs-across-levels", f"{level} · {w['word']}", "the same word uses a different illustration in another level; correct only if the sense differs")

        # A blank page or a teacher page is never a vocabulary page: nothing on it could be compared with the words.
        vocab = [n for n, p in pages if p.get("purpose") == "vocabulary" and p.get("kind") != "blank" and p.get("section") not in qa.TEACHER_SECTIONS]
        if len(vocab) != len(d["vocabularyPages"]):
            rep.f("VOC-01/vocabulary-pages", level, f"{len(vocab)} pages are marked vocabulary; the manifest lists {len(d['vocabularyPages'])} word groups")
        for n, words in zip(vocab, d["vocabularyPages"]):
            where = f"{main} p.{n}"
            text, placed = state["text"].get((main, n)), state["images"].get((main, n), [])
            if text is None:
                continue
            for w in words:
                if not has_word(text, w):
                    rep.f("VOC-01/word-missing-on-page", where, f"core word “{w}” is not printed on its vocabulary page")
                mark = prints.get(norm(w))
                if mark and not any(same_picture(mark, p) for p in placed):
                    rep.f("VOC-02/asset-not-placed", where, f"the illustration of “{w}” is not on its vocabulary page")
            if len(placed) < len(words):
                rep.f("VOC-02/too-few-illustrations", where, f"{len(placed)} pictures for {len(words)} words")
            # The study layout of a level is fixed: picture above the word (A/B; A and B of A–F) or to its left (C, D/E; C to F of A–F).
            rule, tol, shown = layouts.get(level), ART["layoutTolerancePt"], []
            for w in words if rule else ():     # a scheme that has not fixed the layout of a level is not measured for it
                mark = prints.get(norm(w))
                pic = next((box for m, box in state["placed"].get((main, n), []) if mark and same_picture(mark, m)), None)
                names = [box for t, box in state["spans"].get((main, n), []) if has_word(t, w)]
                if pic is None or not names:
                    continue                    # already reported as a missing picture or a missing word
                shown.append(pic)
                centre = lambda r: ((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
                label = min(names, key=lambda r: math.dist(centre(r), centre(pic)))
                if rule == "image-above-word":
                    ok = label.y0 >= pic.y1 - tol and min(label.x1, pic.x1) > max(label.x0, pic.x0)
                else:
                    ok = label.x0 >= pic.x1 - tol and pic.y0 - tol <= centre(label)[1] <= pic.y1 + tol
                if not ok:
                    rep.f("VOC-01/study-layout", where, f"“{w}”: on a {level} vocabulary page the picture stands {'above' if rule == 'image-above-word' else 'to the left of'} its word")
            if shown and (max(r.width for r in shown) - min(r.width for r in shown) > tol or max(r.height for r in shown) - min(r.height for r in shown) > tol):
                rep.f("VOC-01/study-layout", where, "the pictures of one vocabulary page differ in size")
            elif shown and rule != "image-above-word" and max(r.x0 for r in shown) - min(r.x0 for r in shown) > tol:
                rep.f("VOC-01/study-layout", where, "the pictures of this vocabulary page are not in one column")
            others = [w for other in d["vocabularyPages"] if other is not words for w in other]
            extra = [w for w in others if has_word(text, w)]
            if extra:
                rep.r("VOC-01/word-on-other-page", where, f"words of another vocabulary page also appear here: {', '.join(extra)}")

        declared = {p.get("page") for p in d["homework"]}
        marked = {n for n, p in pages if p.get("purpose") == "homework"}
        if declared != marked:
            rep.f("HW-01/page-map-mismatch", level, f"homework pages in the level record {sorted(declared)} differ from pages marked homework {sorted(marked)}")

        taught = {norm(w["word"]) for w in d["coreWords"]} | {norm(w) for w in d.get("extensionWords", [])}
        # Complete pack: the answer key of the level, wherever it is placed, read as text.
        key_text = None
        if qa.schema(manifest) == 2:
            key_text = " ".join(state["text"].get((main, n), "") for n, p in enumerate(layout.get(main, []), 1)
                                if p.get("section") == "answer-key" and level in key_levels(manifest["printSegments"][p["segment"]], p))
        by_purpose = {"homework": set(), "classwork": set()}
        covered = set()
        for t in d["tasks"]:
            file = t.get("file", main)
            where = f"{file} p.{t['page']} · {t['type']}"
            covered.add((file, t["page"]))
            decl = layout[file][t["page"] - 1] if file in layout and t["page"] <= len(layout[file]) else {}
            if decl.get("purpose") in by_purpose:
                by_purpose[decl["purpose"]].add(t["type"])
            text = state["text"].get((file, t["page"]))
            if text is None:
                rep.f("VOC-03/task-page-missing", where, "the page this task names does not exist or has no content")
                continue
            items, bank = t.get("items"), t.get("wordBank")
            if not items and t.get("openEnded") is not True:
                rep.f("VOC-03/answer-data-missing", where, "task has neither answer data (items) nor openEnded: true")
            if bank is not None:
                keys = [norm(w) for w in bank]
                if len(set(keys)) != len(keys):
                    rep.f("VOC-03/word-bank-duplicate", where, "word bank repeats a word")
                for w in bank:
                    if norm(w) not in taught:
                        rep.f("VOC-03/word-bank-outside-taught-words", where, f"word bank word “{w}” is neither a core word nor a declared extension word")
                    if text is not None and not has_word(text, w):
                        rep.f("VOC-03/word-bank-not-on-page", where, f"word bank word “{w}” is not printed on the page")
            answers = []
            for it in items or []:
                prompt, answer = norm(it.get("prompt", "")), norm(it.get("answer", ""))
                answers.append(answer)
                if not prompt or not answer:
                    rep.f("VOC-03/answer-data-missing", where, "an item lacks its prompt or its answer")
                    continue
                if text is not None and prompt not in text:
                    rep.f("VOC-03/prompt-not-on-page", where, f"prompt in the answer data is not printed on the page: “{prompt[:40]}”")
                if bank is not None and answer not in {norm(w) for w in bank}:
                    rep.f("VOC-03/answer-not-in-word-bank", where, f"answer “{answer}” is not in the word bank")
                if bank is None and t.get("answersAreCoreWords") and answer not in taught:
                    rep.f("VOC-03/answer-not-taught", where, f"answer “{answer}” is not a taught word")
                if it.get("example") is not True and has_word(prompt, answer):
                    rep.f("VOC-03/answer-shown-in-prompt", where, f"the answer “{answer}” is printed inside its own question")
                if key_text is not None and not has_word(key_text, answer):
                    rep.r("VOC-03/answer-not-on-answer-key", where, f"the recorded answer “{answer}” is not printed on the answer key of {level}; confirm the key against the answer data")
            if t.get("oneToOne") and len(set(answers)) != len(answers):
                rep.f("VOC-03/answer-repeated", where, "a one-to-one task uses the same answer twice")
        for n in sorted(n for n in marked if (main, n) not in covered):
            rep.f("VAR-01/homework-page-without-task", f"{main} p.{n}", "homework page has no task recorded, so its exercise type is unknown")
        if by_purpose["homework"] and by_purpose["homework"] <= by_purpose["classwork"]:
            rep.r("VAR-01/homework-repeats-classwork", level, "every homework exercise type is also a classwork type; confirm homework is not a copy of classwork")
        state["types"][level] = {k: sorted(v) for k, v in by_purpose.items()}
        merged = qa.distinct_tasks(d["tasks"], by_name_only=True)
        by_name = collections.defaultdict(set)
        for t in d["tasks"]:
            if t["type"] in qa.LIVE.name:
                by_name[qa.LIVE.name[t["type"]]].add(t["type"])
        for ids in by_name.values():
            if len(ids) > 1:
                # The IDs stay separate; what a person settles is whether this pack uses them as one activity.
                rep.r("VAR-01/same-name-two-skills", level, f"{' and '.join(sorted(ids))} carry the same activity name under two skills; confirm they are two different learning operations here"
                      + (f" — counted as one activity the level has {merged} distinct exercise types, below the minimum of {RULES['minDistinctTaskTypes']}"
                         if merged < RULES["minDistinctTaskTypes"] else ""))
        state["marks"] += [m for m in prints.values() if m]
    for code, level, message in qa.family_flags(manifest):
        rep.r(code, level, message)
    return assets


def check_extra_assets(rep, root, manifest, state, cache):
    """Pictures beyond the core words: planned in the manifest, present as files, placed where the plan says."""
    main, marks = qa.worksheet_file(manifest), state["marks"]
    for a in manifest.get("extraAssets", []):
        mark = check_asset(rep, root, a["id"], {"word": a["purpose"], "asset": a["asset"]}, cache, EXTRA_ASSET)
        if not mark:
            continue
        marks.append(mark)
        for p in a["pages"]:
            file = p.get("file", main)
            placed = state["placed"].get((file, p["page"]))
            if placed is not None and not any(same_picture(mark, m) for m, _ in placed):
                rep.f("AST-01/asset-not-placed", f"{file} p.{p['page']}", f"extra asset “{a['id']}” is not on the page the manifest names")
    for (file, n), placed in sorted(state["placed"].items()):
        if any(not any(same_picture(m, known) for known in marks) for m, _ in placed):
            rep.r("AST-01/undeclared-picture", f"{file} p.{n}", "a picture on this page is neither a core-word illustration nor a declared extra asset")


def token_table(rows):
    """Text role → (font family, size, colour), from a list of style tokens."""
    return {str(t.get("role", "")).strip().casefold(): (family(str(t.get("font", ""))), t.get("size"), str(t.get("color", "")).upper())
            for t in (rows if isinstance(rows, list) else []) if isinstance(t, dict)}


def compare_template(rep, manifest):
    """Text roles against the measured template: the values the owner approved, read from the reference
    with --measure and recorded in the rules file. Before that there is nothing to compare with, and
    the template check cannot pass. A difference is for a person: flagged, never failed."""
    template = RULES["templateTokens"]
    want, have = token_table(template.get("tokens")), token_table(manifest.get("styleTokens"))
    if template["status"] != "measured" or not want or not have:
        return
    for role in sorted(set(want) - set(have)):
        rep.r("TPL-01/template-role-not-declared", "manifest", f"text role “{role}” of the measured template is not declared by this pack, so nothing was compared with it; "
              "confirm the pack has no such text, or declare the role")
    for role in sorted(have):
        if role not in want:
            rep.r("TPL-01/role-not-in-template", "manifest", f"text role “{role}” is not in the measured template, so it was not compared with it")
        elif have[role] != want[role]:
            rep.r("TPL-01/token-differs-from-template", "manifest", f"text role “{role}” is {have[role][0]} {have[role][1]} pt {have[role][2]} here; "
                  f"the measured template has {want[role][0]} {want[role][1]} pt {want[role][2]}")
    rep.checked.add("TPL-01")                   # compared in both directions; a role on one side only is flagged above


def compare_previous(rep, manifest, previous):
    """Variety and template against earlier packs. Flags only: repeating on purpose is allowed, silently is not."""
    def rows(m, level):
        tasks = m.get("levels", {}).get(level, {}).get("tasks", []) if isinstance(m.get("levels"), dict) else []
        return [t for t in tasks if isinstance(t, dict)]

    def kinds(m, level, key):
        return {t.get(key) for t in rows(m, level) if t.get(key)}

    compared = []
    for i, old in enumerate(previous, 1):
        label = qa.worksheet_file(old) or f"earlier manifest {i}"
        if isinstance(old, dict) and qa.scheme_id(old) != qa.scheme_id(manifest):
            # AB / C / DE and A to F are different levels, not other names for the same ones: nothing is matched across them.
            rep.r("VAR-01/previous-pack-not-comparable", label, f"this earlier manifest uses the level scheme {qa.scheme_id(old) or 'unknown'}, this pack {qa.scheme_id(manifest)}: "
                  "levels are not translated between schemes, so its exercises were not compared")
            continue
        if not any(kinds(old, level, "type") for level in qa.tiers(manifest)):
            # An empty or foreign JSON file is not an earlier pack: say so instead of comparing nothing in silence.
            rep.r("VAR-01/previous-pack-not-comparable", label, "this earlier manifest records no exercises, so nothing was compared with it")
            continue
        compared.append(label)
        for level in qa.tiers(manifest):
            if not kinds(old, level, "type"):
                # Compared for the other levels only: name the gap instead of passing over it.
                rep.r("VAR-01/previous-pack-not-comparable", f"{label} · {level}", "this earlier manifest records no exercises for this level, so the level was not compared with it")
            elif kinds(manifest, level, "type") and kinds(manifest, level, "type") == kinds(old, level, "type"):
                rep.r("VAR-01/repeats-previous-pack", level, f"exactly the same exercise types as {label}")
            elif any(t.get("type") and not t.get("family") for t in rows(old, level)):
                # The types differ, and the families cannot be compared: say so instead of finding no repeat.
                rep.r("VAR-01/previous-pack-not-comparable", f"{label} · {level}", "this earlier manifest records exercises without their family for this level, so only the exercise types were compared")
            elif kinds(manifest, level, "family") and kinds(manifest, level, "family") == kinds(old, level, "family"):
                rep.r("VAR-01/repeats-previous-pack", level, f"exactly the same Worksheet(HM) families as {label}, with other detailed activities")
        # A change from an earlier pack is a warning sign. Agreeing with one proves nothing about the approved
        # template, since both packs can share the same wrong size: only compare_template can show TPL-01 as passed.
        now, then = token_table(manifest.get("styleTokens")), token_table(old.get("styleTokens"))
        for role in sorted(set(now) & set(then)):
            if now[role] != then[role]:
                rep.r("TPL-01/token-changed", "manifest", f"text role “{role}” is {now[role][0]} {now[role][1]} pt {now[role][2]} here and {then[role][0]} {then[role][1]} pt {then[role][2]} in {label}")
    named = manifest.get("variety", {}).get("previousPacks", []) if isinstance(manifest.get("variety"), dict) else []
    rep.info.append(f"earlier packs · compared with {len(compared)} manifest(s): {', '.join(compared) or 'none'} · the manifest names {len(named)}: {', '.join(named) or 'none'}"
                    " · whether these are the same packs is for a person to confirm")


def compare_vocabulary(rep, manifest, previous):
    """The vocabulary plan against the plans of earlier packs (Core Principles §4.1). Flags only, and only about
    the record: an id that changed what it stands for, and a target recorded as new that an earlier pack already
    has at this level. How hard a word is, and whether the step from the earlier packs is too large, is not
    measured here: the mix of each earlier pack is printed for the person who reviews LVL-01."""
    if manifest.get("vocabularyPlan") is None or qa.vocabulary_plan_errors(manifest):
        return
    say = lambda mix: " / ".join(f"{r.capitalize()} {mix[r]}" for r in PLAN["roles"])
    for i, old in enumerate(previous, 1):
        label = qa.worksheet_file(old) or f"earlier manifest {i}"
        if old.get("vocabularyPlan") is None or qa.vocabulary_plan_errors(old):
            rep.info.append(f"vocabulary plan · {label} records no usable plan, so its vocabulary was not compared: a missing baseline is recorded, not invented")
            continue
        same_scheme = qa.scheme_id(old) == qa.scheme_id(manifest)
        meaning = {t["id"]: t for level in qa.tiers(old) for t in qa.plan_targets(old, level)}
        if not same_scheme:
            rep.info.append(f"vocabulary plan · {label} uses the level scheme {qa.scheme_id(old)}: its levels are not this pack's levels, so only what each target id stands for "
                            "was compared; whether a learner met a word before is recorded by a person, never inferred from a level letter")
        for level in qa.tiers(manifest):
            then = qa.plan_targets(old, level) if same_scheme else []
            taught = {qa.target_sense(t) for t in then}
            for t in qa.plan_targets(manifest, level):
                o = meaning.get(t["id"])
                if o is not None and qa.target_sense(o) != qa.target_sense(t):
                    rep.r("VOC-01/target-id-means-something-else", level, f"target id {t['id']} is “{t['lemma']}: {t['sense']}” ({t['pos']}) here and "
                          f"“{o['lemma']}: {o['sense']}” ({o['pos']}) in {label}; an id keeps one lemma and sense")
                elif t["status"] in ("new", "unknown") and qa.target_sense(t) in taught:
                    rep.r("VOC-01/recorded-new-but-in-earlier-pack", level, f"“{t['word']}” is recorded as {t['status']}, but {label} has the same lemma and sense for this level; "
                          "record it as review with its history, or confirm it is new to these learners")
            if same_scheme:
                rep.info.append(f"vocabulary mix · {level} · {label}: {say(qa.role_mix(then, qa.study_words(old, level)))}")


def vocabulary_summary(rep, manifest):
    """What the plan records, in one line per level, for the person who reviews it. No judgement."""
    start = PLAN["appliesFrom"]
    since = f"{start['year']}-{start['month']:02d} W{start['week']:02d}"
    if manifest.get("vocabularyPlan") is None:
        if not qa.plan_required(manifest):
            rep.info.append(f"vocabulary plan · not recorded: the pack is dated before {since}, so none is owed, and nothing about its vocabulary calibration was checked")
        return
    if qa.vocabulary_plan_errors(manifest):
        return
    say = lambda mix: " / ".join(f"{r.capitalize()} {mix[r]}" for r in PLAN["roles"])
    for level in qa.tiers(manifest):
        targets = qa.plan_targets(manifest, level)
        count = {s: sum(1 for t in targets if t["status"] == s) for s in PLAN["statuses"]}
        rep.info.append(f"vocabulary plan · {level} · {say(qa.role_mix(targets, qa.study_words(manifest, level)))} (planning default {say(qa.scheme(manifest)['planningMix'][level])})"
                        f" · {count['new']} new, {count['review']} review" + (f", {count['unknown']} with unknown history" if count["unknown"] else "")
                        + " · the record is complete; whether the roles, rationales and expected outcomes are right is for a person")


def check_headers(state):
    """The topic header has one style and one place on every page of the same paper format."""
    groups = collections.defaultdict(list)
    for bad, paper, style, at in state["headers"]:
        groups[paper].append((bad, style, at))
    tol = ART["headerPositionTolerancePt"]
    for rows in groups.values():
        style = collections.Counter(r[1] for r in rows).most_common(1)[0][0]
        x, y = (sorted(r[2][i] for r in rows)[len(rows) // 2] for i in (0, 1))
        for bad, own, at in rows:
            if own != style:
                bad("HDR-01/topic-inconsistent", f"topic header is set in {own[0]} {own[1]} pt; the other pages use {style[0]} {style[1]} pt")
            elif abs(at[0] - x) > tol or abs(at[1] - y) > tol:
                bad("HDR-01/topic-inconsistent", f"topic header starts at {at[0]:.0f}, {at[1]:.0f} pt; on the other pages it starts at {x:.0f}, {y:.0f} pt")


def evidence(rep, manifest):
    """One line per check: what the files showed, and what a person recorded. Neither replaces the other.
    A failure or a flag is shown first; PASS is shown only for a check whose measurements all ran."""
    reviews = manifest.get("reviews", {}) if isinstance(manifest, dict) and isinstance(manifest.get("reviews"), dict) else {}
    try:
        uncalibrated = set(PLAN["calibrationReviewIds"]) if isinstance(manifest, dict) and qa.vocabulary_plan_errors(manifest) else set()
    except (KeyError, TypeError, AttributeError, ValueError):
        uncalibrated = set(PLAN["calibrationReviewIds"])     # a plan that cannot be read supports nothing
    for rid in RULES["requiredReviewIds"]:
        if any(x["code"].startswith(rid + "/") for x in rep.fail):
            auto = "FAIL"
        elif any(x["code"].startswith(rid + "/") for x in rep.review):
            auto = "FLAGGED"
        else:
            auto = "PASS" if rid in rep.checked else "NOT CHECKED"      # TPL-01: only compare_template marks it checked
        status = reviews.get(rid, {}).get("status") if isinstance(reviews.get(rid), dict) else None
        if rid in uncalibrated and status == "PASS":    # a recorded PASS without the plan it rests on is not a PASS (Core §4.1);
            status = "NOT CHECKED"                      # a FAIL a person recorded stays a FAIL
        rep.evidence.append({"id": rid, "automated": auto, "person": status if status in RULES["reviewStatuses"] else "NOT CHECKED"})


def measure(path):
    """Read the template values out of one PDF: what is there, not what should be there."""
    doc = fitz.open(path)
    styles, pitches, pictures, sizes = {}, collections.Counter(), collections.Counter(), collections.Counter()
    left = top = right = bottom = None
    top_lines = []
    for n, page in enumerate(doc, 1):
        # Everything is reported as the reader sees the page, so a page saved turned measures the same.
        paper, turn = page.rect, page.rotation_matrix
        sizes[(round(page.rect.width, 1), round(page.rect.height, 1))] += 1
        boxes = []
        for b in page.get_text("dict")["blocks"]:
            last = None
            for l in b.get("lines", []):
                spans = [s for s in l["spans"] if s["text"].strip()]
                if not spans:
                    continue
                box = fitz.Rect(l["bbox"]) * turn
                boxes.append(box)
                for s in spans:
                    key = (re.sub(r"^[A-Z]{6}\+", "", s["font"]), round(s["size"], 1), "#%06X" % s["color"])
                    e = styles.setdefault(key, {"characters": 0, "pages": set(), "sample": s["text"].strip()[:40]})
                    e["characters"] += len(s["text"].strip())
                    e["pages"].add(n)
                x, y = fitz.Point(spans[0]["origin"]) * turn
                if last is not None and 2 < y - last < 80:
                    pitches[(round(spans[0]["size"], 1), round((y - last) * 2) / 2)] += 1
                last = y
                if n == 1 and box.y1 <= paper.height * RULES["topicHeader"]["topBandShare"]:
                    top_lines.append({"text": " ".join(s["text"].strip() for s in spans)[:60], "x": round(x, 1), "baseline": round(y, 1), "size": round(spans[0]["size"], 1)})
        for im in page.get_image_info():
            r = fitz.Rect(im["bbox"]) * turn
            boxes.append(r)
            pictures[(round(r.width), round(r.height))] += 1
        if boxes:
            l, t, r, b = min(x.x0 for x in boxes), min(x.y0 for x in boxes), paper.width - max(x.x1 for x in boxes), paper.height - max(x.y1 for x in boxes)
            left, top, right, bottom = (v if old is None else min(old, v) for old, v in zip((left, top, right, bottom), (l, t, r, b)))
    ordered = sorted(styles.items(), key=lambda kv: -kv[1]["characters"])
    return {
        "file": Path(path).name, "pages": doc.page_count,
        "pageSizesPt": [{"width": w, "height": h, "pages": c} for (w, h), c in sizes.most_common()],
        "styles": [{"font": f, "size": z, "color": c, "characters": e["characters"], "pages": len(e["pages"]), "sample": e["sample"]} for (f, z, c), e in ordered],
        "smallestMarginsPt": None if left is None else {"left": round(left, 1), "top": round(top, 1), "right": round(right, 1), "bottom": round(bottom, 1)},
        "lineDistancesPt": [{"size": z, "distance": d, "times": c} for (z, d), c in pitches.most_common(8)],
        "pictureSizesPt": [{"width": w, "height": h, "times": c} for (w, h), c in pictures.most_common(8)],
        "firstPageHeaderBand": top_lines,
        "proposedStyleTokens": [{"role": "", "font": f, "size": z, "color": c} for (f, z, c), _ in ordered],
    }


def write_report(path, data):
    """Write the whole report beside its target, then put it in place in one step, so that a write that
    fails half-way leaves an earlier report at that path as it was. Returns what went wrong, or None."""
    target = Path(path)
    # A short name of its own: a name built from the target's would be too long for a target near the limit.
    tmp = target.with_name(f".report-{os.getpid()}-{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, target)
    except OSError as e:
        try:
            tmp.unlink()
        except OSError:
            pass
        return f"{type(e).__name__}: {e.strerror or e}"
    return None


def lifecycle_claim(rep, manifest):
    """Verified and Publication_Ready are claims about this exact file. A file that fails a measurement, or
    that was measured against anything but the approved rules, does not carry them."""
    if not isinstance(manifest, dict) or qa.schema(manifest) != 2:
        return
    pack = manifest.get("pack")
    life = pack.get("lifecycle") if isinstance(pack, dict) else None
    status = life.get("status") if isinstance(life, dict) else None
    if status not in PACK["verifiedStatuses"]:
        return
    why = []
    if rep.fail:                                # a page that could not be measured is one of these
        why.append(f"{len(rep.fail)} failure(s) in this run")
    if rep.basis.get("kind") != "approved" or not rep.basis.get("verified"):
        why.append(f"the run was not checked against the approved branch (--approved-ref {RULES['approvedRefs'][0]})")
    if why:
        rep.f("PDF-02/lifecycle-status-not-supported", "manifest", f"the pack is named {status}, but " + "; ".join(why))


def run(manifest, root, approved_ref=None, previous=None, candidate_ref=None):
    rep = Report()
    root = Path(root)
    try:
        return measure_pack(rep, manifest, root, approved_ref, previous, candidate_ref)
    finally:
        lifecycle_claim(rep, manifest)
        evidence(rep, manifest)


def measure_pack(rep, manifest, root, approved_ref, previous, candidate_ref=None):
    ref = candidate_ref or approved_ref
    if ref and isinstance(manifest, dict):
        errors = qa.policy_commit_errors(manifest.get("policyCommit"), ref, candidate=bool(candidate_ref))
        if not candidate_ref and ref not in RULES["approvedRefs"]:
            # Naming a branch "approved" on the command line does not make it the approved one.
            errors.insert(0, f"--approved-ref takes the approved branch only ({' or '.join(RULES['approvedRefs'])}); {ref} is not it. "
                             "A check with the rules of any other branch or commit is a pilot: use --candidate-ref")
        for e in errors:
            rep.f("SRC-01/policy-commit", "manifest", e)
        rep.basis = {"kind": "candidate" if candidate_ref else "approved", "ref": ref, "commit": qa.resolve_ref(ref),
                     "policyCommit": manifest.get("policyCommit"), "verified": not errors}
        if not candidate_ref:
            rep.checked.add("SRC-01")           # a candidate branch is not approved policy: SRC-01 stays NOT CHECKED in a pilot
    if RULES["templateTokens"]["status"] != "measured":
        rep.info.append("template · the style-token table is proposed, not measured from the owner-approved reference: TPL-01 is not reported as passed; "
                        "text roles are compared with the pack's own tokens and with earlier packs only")
    elif isinstance(manifest, dict):
        compare_template(rep, manifest)
    rep.info.append("contract · " + qa.contract(manifest))
    structural = qa.validate(manifest)
    for e in structural:
        rep.f("MANIFEST", "manifest", e)
    # A review that is not recorded as passed keeps the pack NOT READY, but the files can still be
    # measured. Anything else wrong in the manifest means its page numbers cannot be trusted.
    if any(not re.match(r"[A-Z]+-\d+: ", e) for e in structural):
        return rep
    layout = qa.page_layout(manifest)
    if qa.worksheet_file(manifest) is None:
        rep.f("PDF-02/worksheet-file", "manifest", "exactly one file must end in _Worksheet.pdf (split pack); a complete pack names exactly one PDF")
        return rep
    if not manifest.get("styleTokens"):
        rep.f("TYPO-01/style-token", "manifest", "styleTokens missing: declare the font, size and colour of every text role")
    state = {"text": {}, "images": {}, "placed": {}, "spans": {}, "headers": [], "marks": [], "types": {}}
    opened = {f["name"]: check_pdf(rep, root, f, layout.get(f["name"], []), manifest, state) for f in manifest["files"]}
    declared = {f["name"] for f in manifest["files"]}
    for extra in sorted(p.name for p in root.glob("*.pdf") if p.name not in declared):
        rep.f("PDF-02/undeclared-file", extra, "PDF in the pack folder is not listed in the manifest")
    check_headers(state)
    if all(opened.values()):
        cache = check_levels(rep, root, manifest, layout, state)
        check_extra_assets(rep, root, manifest, state, cache)
        if not rep.incomplete:
            rep.checked |= set(AUTOMATED)
    if previous:
        compare_previous(rep, manifest, previous)
        compare_vocabulary(rep, manifest, previous)
    else:
        named = ", ".join(manifest.get("variety", {}).get("previousPacks", [])) or "none"
        rep.info.append(f"earlier packs · not compared: no --previous manifest was given (the manifest names: {named})")
    start = {}
    complete = qa.schema(manifest) == 2
    for s in manifest["printSegments"]:
        first = start.get(s["file"], 0) + 1
        start[s["file"]] = first + len(s["pages"]) - 1
        if complete:
            audience = "TEACHER ONLY" if s["section"] in qa.TEACHER_SECTIONS else "student print range"
            rep.info.append(f"print range · {s['bookmark']} · {audience} · p.{first}–{start[s['file']]} · {s['orientation']} · {s['duplex']}")
        else:
            rep.info.append(f"print range · {s.get('label', 'segment')} · {s['file']} p.{first}–{start[s['file']]}")
    for code, where, message in qa.pack_flags(manifest) + qa.vocabulary_flags(manifest):
        rep.r(code, where, message)
    vocabulary_summary(rep, manifest)
    rep.info.append("artwork · the files were measured for presence, placement, resolution, proportion and clipping only. An automated PASS under IMG-01, AST-01 or VOC-02 "
                    "says nothing about illustration quality, fidelity to the approved reference or meaning: those are a person's side-by-side review (Core §§5.1, 6.1)")
    if complete:
        rep.info.append("teacher pages · file integrity, page size and style tokens were measured; the header, Name and Date and colour-mode rules "
                        "are rules of student pages and were not applied; whether the answers and the teaching notes are right is for a person")
    for level, types in state["types"].items():
        rep.info.append(f"exercise types · {level} · classwork {', '.join(types['classwork']) or '—'} · homework {', '.join(types['homework']) or '—'}")
        rep.info.append(f"Worksheet(HM) families · {level} · {', '.join(sorted({t['family'] for t in manifest['levels'][level]['tasks']}))}")
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("manifest", nargs="?")
    ap.add_argument("--dir", help="folder that holds the PDFs and the illustration files")
    ap.add_argument("--previous", nargs="+", default=[], metavar="MANIFEST", help="manifests of the earlier packs to compare variety and style tokens with")
    ap.add_argument("--measure", metavar="PDF", help="print the fonts, sizes, colours, margins and line distances found in one PDF, then stop")
    ap.add_argument("--json", help="write the full result here (keep it private)")
    basis = ap.add_mutually_exclusive_group()
    basis.add_argument("--approved-ref", help="also require the manifest's policyCommit to be part of this branch, e.g. origin/main")
    basis.add_argument("--candidate-ref", metavar="BRANCH_OR_SHA", help="pilot before a merge: require policyCommit to be part of this candidate branch instead; "
                       "the result is marked as a pilot and is never a check against the approved main")
    a = ap.parse_args()
    if a.measure:
        try:
            found = measure(a.measure)
        except Exception as e:
            print(f"CANNOT MEASURE {a.measure}: {type(e).__name__}")
            return 1
        print(json.dumps(found, ensure_ascii=False, indent=2))
        return 0
    if not a.manifest or not a.dir:
        ap.error("a manifest and --dir are required (or use --measure PDF)")
    try:
        manifest = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
        previous = [json.loads(Path(p).read_text(encoding="utf-8")) for p in a.previous]
        if not all(isinstance(p, dict) for p in previous):
            raise ValueError("an earlier manifest is not a JSON object")
    except (OSError, ValueError) as e:
        print("INVALID MANIFEST:", e)
        return 1
    if a.json:
        # The report must never replace something it reports on: the manifest, a PDF or a picture.
        target, root = Path(a.json).resolve(), Path(a.dir).resolve()
        inputs = {Path(a.manifest).resolve(), *(Path(x).resolve() for x in a.previous)}
        if isinstance(manifest, dict):
            inputs |= {(root / str(f.get("name"))).resolve() for f in manifest.get("files", []) if isinstance(f, dict)}
            levels = manifest.get("levels", {})
            inputs |= {(root / str(w.get("asset"))).resolve() for d in (levels.values() if isinstance(levels, dict) else []) if isinstance(d, dict)
                       for w in d.get("coreWords", []) if isinstance(w, dict)}
            extras = manifest.get("extraAssets")
            inputs |= {(root / str(x.get("asset"))).resolve() for x in (extras if isinstance(extras, list) else []) if isinstance(x, dict)}
        # samefile also catches a second name for the same file (a hard link), which resolve() does not.
        same = target.exists() and any(p.exists() and target.samefile(p) for p in inputs)
        if target in inputs or same or (target.exists() and target.suffix.lower() != ".json"):
            print(f"REFUSED: --json {a.json} would overwrite an input or an existing non-report file; choose another path")
            return 2
    try:
        rep = run(manifest, a.dir, a.approved_ref, previous, a.candidate_ref)
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        print(f"INVALID MANIFEST: {type(e).__name__}: {e}")
        return 1
    b = rep.basis
    pilot = b["kind"] == "candidate"
    if pilot:
        print(f"BASIS  PILOT — rules of the candidate {b['ref']} at commit {b['commit'] or 'unknown'}"
              + ("" if b["verified"] else " (policy commit not verified, see SRC-01)")
              + ". This is not a check against the approved main, and its result is not a release decision.")
    elif b["kind"] == "approved":
        print(f"BASIS  approved branch {b['ref']} at commit {b['commit'] or 'unknown'}" + ("" if b["verified"] else " — policy commit not verified, see SRC-01"))
    else:
        print("BASIS  not verified — neither --approved-ref nor --candidate-ref was given, so the rules applied are those of this checkout, whatever it holds")
    for title, rows in (("FAIL", rep.fail), ("REVIEW", rep.review)):
        for x in rows:
            print(f"{title}  {x['code']}  {x['where']}: {x['message']}")
    for line in rep.info:
        print("INFO  " + line)
    for code, question in HUMAN:
        print(f"HUMAN  {code}  {question}")
    for e in rep.evidence:
        print(f"EVIDENCE  {e['id']}  automated: {e['automated']}  ·  person: {e['person']}")
    unwritten = write_report(a.json, {"basis": rep.basis, "contract": qa.contract(manifest), "fail": rep.fail, "review": rep.review, "info": rep.info, "human": HUMAN, "evidence": rep.evidence}) if a.json else None
    tag = "PILOT ON CANDIDATE RULES: " if pilot else ""
    if rep.fail:
        print(f"{tag}NOT READY — {len(rep.fail)} measured failure(s)")
    else:
        print(f"{tag}MEASURED CHECKS PASS — not a release: {len(rep.review)} flagged item(s) must be resolved and {len(HUMAN)} standing questions need a recorded human answer before final approval")
    if unwritten:
        # The run above is complete, but the evidence file that was asked for does not exist: that is not a normal end.
        print(f"REPORT NOT WRITTEN: {a.json} ({unwritten}). A report that was already at that path is unchanged; it is not the report of this run.")
        return 2
    return 1 if rep.fail else 0


if __name__ == "__main__":
    sys.exit(main())
