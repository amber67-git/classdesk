"""Check the real PDF and image files of a worksheet pack against its manifest.

    python3 .github/scripts/worksheet-artifact-qa.py MANIFEST.json --dir PACK_FOLDER [--json REPORT.json] [--approved-ref origin/main]

Needs PyMuPDF and Pillow. Run it privately on the real pack: packs, scans, answer data and the
report it writes stay out of the public repository. CI runs it only on synthetic packs built by
worksheet-fixtures.py.

Three kinds of result:
  FAIL    a measured fact breaks a written rule; the pack is NOT READY
  REVIEW  the measurement is a warning sign only; a person has to look at the named page
  HUMAN   questions no measurement answers (meaning, teaching fit, what a picture shows)
A run without FAIL is not a release: every REVIEW and HUMAN line still needs a recorded answer.
"""
import argparse
import hashlib
import importlib.util
import io
import json
import math
import re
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
RULES, ART = qa.RULES, qa.RULES["artifact"]

# What no file measurement can decide. Printed with every run so that a green run is never read as approval.
HUMAN = [
    ("SRC-01", "Every book word and book question is in the real book text."),
    ("VOC-01", "The core words are distinct in meaning; near-synonyms are not counted as two targets."),
    ("VOC-02", "Each picture shows the taught sense of its word and is clear at print size."),
    ("VOC-03", "Each question has one defensible answer; the taught sense and part of speech match; no language or fact error."),
    ("LVL-01", "Difficulty rises from A/B to C to D/E and suits the learner's age."),
    ("HW-01", "Each homework page is substantive, usable at home, and not a copy of classwork."),
    ("TYPO-01", "Writing room, answer-line length, page balance and page breaks suit a child writing by hand."),
    ("IMG-01", "No neighbouring fragments, clipped faces or limbs, confusing or frightening scenes; one art direction across the pack."),
    ("CUT-01", "A printed duplex proof: cut-outs have a clean back and the menu folds the right way."),
    ("ACT-01", "No duplicated common activity; speaking cards kept only with a real interactive purpose."),
    ("VAR-01", "Different IDs really are different learning operations; speaking produces real language output."),
    ("NEWS-01", "Speakers sit under their real position; source is attributed; no unsupported quotation."),
    ("RP-01", "Order and bill wording and arithmetic agree; stickers fit at 100% print scale."),
    ("REG-01", "Approved pages and assets that should be unchanged are unchanged."),
]


class Report:
    def __init__(self):
        self.fail, self.review, self.info = [], [], []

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


def check_asset(rep, root, level, word, cache):
    rel = word.get("asset", "")
    where = f"{level} · {word.get('word')} · {rel}"
    path = (root / rel).resolve()
    if Path(rel).is_absolute() or root.resolve() not in path.parents:
        return rep.f("VOC-02/asset-missing", where, "illustration must be a file inside the pack folder")
    if rel in cache:
        return cache[rel]
    cache[rel] = None
    if not path.is_file():
        return rep.f("VOC-02/asset-missing", where, "illustration file not found")
    try:
        with Image.open(path) as probe:
            probe.verify()
        image = Image.open(path)
        image.load()
    except Exception as e:
        return rep.f("VOC-02/asset-broken", where, f"illustration cannot be read ({type(e).__name__})")
    rgba = image.convert("RGBA")
    solid = flat(rgba)
    if max(hi - lo for lo, hi in solid.getextrema()) < 12:
        return rep.f("VOC-02/asset-blank", where, "illustration is a single flat colour")
    w, h = rgba.size
    border = [rgba.getpixel((x, y)) for x in range(w) for y in (0, h - 1)] + [rgba.getpixel((x, y)) for y in range(h) for x in (0, w - 1)]
    inked = sum(1 for r, g, b, a in border if a > 16 and min(r, g, b) < 235)
    if inked / len(border) > ART["assetEdgeShare"]:
        rep.f("IMG-01/asset-edge", where, "artwork touches the edge of the image: no white margin, likely cropped")
    cache[rel] = fingerprint(solid)
    return cache[rel]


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

    labels = RULES["labels"]
    label_at = {k: re.compile(r"(?<![A-Za-z])" + re.escape(v) + r"(?![A-Za-z])") for k, v in labels.items()}
    tokens = [(family(t["font"]), float(t["size"]), t["color"]) for t in manifest.get("styleTokens", [])]
    label_styles = {k: set() for k in labels}
    digests, decoded = {}, {}        # decoded: one picture is usually placed on several pages
    base_w, base_h = ART["pageSizePt"]
    edge = ART["reviewEdgeMarginPt"]
    for n, (page, decl) in enumerate(zip(doc, pages), 1):
        where = f"{name} p.{n}"
        kind, purpose, level = decl.get("kind"), decl.get("purpose", "other"), decl.get("level")
        allow = set(decl.get("allow", []))

        def bad(code, msg):
            # A page-level exception recorded in the manifest turns a failure into a line a person must confirm.
            if code in allow:
                rep.r(code, where, f"{msg} — exception in the manifest: {decl.get('allowReason')}")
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
            continue
        if kind == "cutout" and n % 2 == 0:
            rep.r("CUT-01/global-parity", where, "cut-out sheet sits on an even page of the whole file: print by the segment ranges, not the whole file")
        digest = hashlib.sha256(gray.samples).hexdigest()
        if purpose == "homework" and (level, digest) in digests:
            rep.f("HW-01/duplicate-page", where, f"homework page is identical to p.{digests[(level, digest)]}; a repeated page does not count")
        elif digest in digests and purpose in ("homework", "classwork"):
            rep.r("LVL-01/same-page-in-two-levels", where, f"page is identical to p.{digests[digest]} of another level")
        digests.setdefault((level, digest), n)
        digests.setdefault(digest, n)
        raw = " ".join(s["text"] for _, spans in lines for s in spans)
        text = norm(raw)
        state["text"][(name, n)] = text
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
        prints = []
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
                rep.r("IMG-01/inline-image", where, "inline picture: cropping and identity were not measured")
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
            if abs(b) < 1e-3 and abs(c) < 1e-3 and a > 0 and d > 0 and page.rotation == 0:
                shown = page.get_pixmap(clip=box, dpi=72, colorspace=fitz.csGRAY)
                shown = Image.frombytes("L", (shown.width, shown.height), shown.samples).resize((64, 64), Image.LANCZOS)
                diff = ImageChops.difference(shown, thumb)
                if sum(1 for p in diff.getdata() if p > 60) / 4096 > ART["hiddenImageShare"]:
                    bad("IMG-01/clipped-or-covered", "part of a picture is hidden: clipped by a frame or covered by another object")
            else:
                rep.r("IMG-01/rotated", where, "rotated picture or rotated page: cropping was not measured")
        state["images"][(name, n)] = prints
    for key, styles in label_styles.items():
        if len(styles) > 1:
            rep.f("TYPO-01/label-inconsistent", name, f"the {labels[key]} label is set in {len(styles)} different fonts or sizes")
    return doc.page_count


def check_levels(rep, root, manifest, layout, state):
    main = qa.worksheet_file(manifest)
    assets = {}
    senses = {}
    for level in RULES["levels"]:
        d = manifest["levels"][level]
        pages = [(n, p) for n, p in enumerate(layout.get(main, []), 1) if p.get("level") == level]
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

        vocab = [n for n, p in pages if p.get("purpose") == "vocabulary"]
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
            others = [w for other in d["vocabularyPages"] if other is not words for w in other]
            extra = [w for w in others if has_word(text, w)]
            if extra:
                rep.r("VOC-01/word-on-other-page", where, f"words of another vocabulary page also appear here: {', '.join(extra)}")

        declared = {p.get("page") for p in d["homework"]}
        marked = {n for n, p in pages if p.get("purpose") == "homework"}
        if declared != marked:
            rep.f("HW-01/page-map-mismatch", level, f"homework pages in the level record {sorted(declared)} differ from pages marked homework {sorted(marked)}")

        taught = {norm(w["word"]) for w in d["coreWords"]} | {norm(w) for w in d.get("extensionWords", [])}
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
            if t.get("oneToOne") and len(set(answers)) != len(answers):
                rep.f("VOC-03/answer-repeated", where, "a one-to-one task uses the same answer twice")
        for n in sorted(n for n in marked if (main, n) not in covered):
            rep.f("VAR-01/homework-page-without-task", f"{main} p.{n}", "homework page has no task recorded, so its exercise type is unknown")
        if by_purpose["homework"] and by_purpose["homework"] <= by_purpose["classwork"]:
            rep.r("VAR-01/homework-repeats-classwork", level, "every homework exercise type is also a classwork type; confirm homework is not a copy of classwork")
        state["types"][level] = {k: sorted(v) for k, v in by_purpose.items()}


def run(manifest, root, approved_ref=None):
    rep = Report()
    root = Path(root)
    if approved_ref and isinstance(manifest, dict):
        for e in qa.policy_commit_errors(manifest.get("policyCommit"), approved_ref):
            rep.f("SRC-01/policy-commit", "manifest", e)
    structural = qa.validate(manifest)
    for e in structural:
        rep.f("MANIFEST", "manifest", e)
    if structural:
        return rep          # page numbers cannot be trusted; fix the manifest first
    layout = qa.page_layout(manifest)
    if qa.worksheet_file(manifest) is None:
        rep.f("PDF-02/worksheet-file", "manifest", "exactly one file must end in _Worksheet.pdf")
        return rep
    if not manifest.get("styleTokens"):
        rep.f("TYPO-01/style-token", "manifest", "styleTokens missing: declare the font, size and colour of every text role")
    state = {"text": {}, "images": {}, "homework_seen": set(), "title_seen": set(), "types": {}}
    opened = {f["name"]: check_pdf(rep, root, f, layout.get(f["name"], []), manifest, state) for f in manifest["files"]}
    declared = {f["name"] for f in manifest["files"]}
    for extra in sorted(p.name for p in root.glob("*.pdf") if p.name not in declared):
        rep.f("PDF-02/undeclared-file", extra, "PDF in the pack folder is not listed in the manifest")
    if all(opened.values()):
        check_levels(rep, root, manifest, layout, state)
    start = {}
    for s in manifest["printSegments"]:
        first = start.get(s["file"], 0) + 1
        start[s["file"]] = first + len(s["pages"]) - 1
        rep.info.append(f"print range · {s.get('label', 'segment')} · {s['file']} p.{first}–{start[s['file']]}")
    for level, types in state["types"].items():
        rep.info.append(f"exercise types · {level} · classwork {', '.join(types['classwork']) or '—'} · homework {', '.join(types['homework']) or '—'}")
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("manifest")
    ap.add_argument("--dir", required=True, help="folder that holds the PDFs and the illustration files")
    ap.add_argument("--json", help="write the full result here (keep it private)")
    ap.add_argument("--approved-ref", help="also require the manifest's policyCommit to be part of this branch, e.g. origin/main")
    a = ap.parse_args()
    try:
        manifest = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("INVALID MANIFEST:", e)
        return 1
    if a.json:
        # The report must never replace something it reports on: the manifest, a PDF or a picture.
        target, root = Path(a.json).resolve(), Path(a.dir).resolve()
        inputs = {Path(a.manifest).resolve()}
        if isinstance(manifest, dict):
            inputs |= {(root / str(f.get("name"))).resolve() for f in manifest.get("files", []) if isinstance(f, dict)}
            levels = manifest.get("levels", {})
            inputs |= {(root / str(w.get("asset"))).resolve() for d in (levels.values() if isinstance(levels, dict) else []) if isinstance(d, dict)
                       for w in d.get("coreWords", []) if isinstance(w, dict)}
        # samefile also catches a second name for the same file (a hard link), which resolve() does not.
        same = target.exists() and any(p.exists() and target.samefile(p) for p in inputs)
        if target in inputs or same or (target.exists() and target.suffix.lower() != ".json"):
            print(f"REFUSED: --json {a.json} would overwrite an input or an existing non-report file; choose another path")
            return 2
    try:
        rep = run(manifest, a.dir, a.approved_ref)
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        print(f"INVALID MANIFEST: {type(e).__name__}: {e}")
        return 1
    for title, rows in (("FAIL", rep.fail), ("REVIEW", rep.review)):
        for x in rows:
            print(f"{title}  {x['code']}  {x['where']}: {x['message']}")
    for line in rep.info:
        print("INFO  " + line)
    for code, question in HUMAN:
        print(f"HUMAN  {code}  {question}")
    if a.json:
        Path(a.json).write_text(json.dumps({"fail": rep.fail, "review": rep.review, "info": rep.info, "human": HUMAN}, ensure_ascii=False, indent=2), encoding="utf-8")
    if rep.fail:
        print(f"NOT READY — {len(rep.fail)} measured failure(s)")
        return 1
    print(f"MEASURED CHECKS PASS — not a release: {len(rep.review)} flagged item(s) and {len(HUMAN)} standing questions need a recorded human answer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
