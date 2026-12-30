"""Build synthetic worksheet packs for the regression test.

Nothing here comes from a real pack. The three packs borrow only the unit names (Wolf, Float or
Sink, At the Restaurant) and their level structure; the words are everyday words chosen for the
test, the pictures are generated shapes, the sentences are placeholders, and the year 2000 dates
are deliberately not real curriculum weeks. Every page says so in its footer.

`build(folder, unit, fault)` writes the PDFs, the illustration files and manifest.json. A fault
name makes one specific thing wrong, so the test can prove the checker notices it.

Two contracts are built. Without a prefix: the legacy split pack (one _Worksheet PDF, a role-play
PDF for the restaurant). "cp": the complete pack of Core Principles §2.1 (schemaVersion 2) — one PDF
with the Teacher Guide, the student pages of each level followed by its teacher-only answer key,
and the shared activity material once. "cp-…" is one fault of the complete pack; "cp+…" is a fault
of the split pack built into a complete pack, to prove the student-page checks still apply there.
"""
import hashlib
import json
import math
import random
import re
from pathlib import Path

import fitz
from PIL import Image, ImageDraw

A4 = (595.28, 841.89)
BLACK, RED = (0, 0, 0), (0xC2 / 255, 0x21 / 255, 0x26 / 255)
FOOTER = "SYNTHETIC TEST PAGE - not a real worksheet"
UNITS = {
    "wolf": ("2000_JAN_01_Wolf", ["wolf", "pack", "howl", "fur", "den", "paw", "hunt", "forest", "moon", "tail", "cub", "snow"]),
    "float": ("2000_JAN_02_Float_or_Sink", ["float", "sink", "water", "boat", "rock", "cork", "heavy", "light", "coin", "leaf", "sponge", "metal"]),
    "restaurant": ("2000_JAN_03_At_the_Restaurant", ["menu", "order", "waiter", "table", "fork", "spoon", "plate", "drink", "soup", "bill", "chef", "napkin"]),
}
TOPICS = {"wolf": "Wolf", "float": "Float or Sink", "restaurant": "At the Restaurant"}
LEVELS = {"AB": 6, "C": 10, "DE": 12}
LABEL = {"AB": "A/B", "C": "C", "DE": "D/E"}
KEY_TITLE = "Answer Key & Teaching Notes"
ORANGE, BLUE = (0.95, 0.55, 0.1), (0.1, 0.3, 0.9)
NAME_DATE = "Name: ____________    Date: ____________"
PALE = (0.85, 0.92, 1.0)
TURNED = ("vocabulary-page-saved-turned", "turned-vocabulary-picture-right", "turned-topic-moved", "turned-name-date-left")


REGISTRY = json.loads((Path(__file__).resolve().parents[2] / "curriculum/activity-registry.json").read_text(encoding="utf-8"))
RULES = json.loads((Path(__file__).resolve().parents[2] / "curriculum/worksheet-rules.json").read_text(encoding="utf-8"))
PLAN = RULES["vocabularyPlan"]
AF_ID = "af-v1"                                 # the six-level scheme of Core §4.3; a pack built with the fault "af…" uses it
AF = RULES["levelSchemes"][AF_ID]
REQUIRED_COMPLETE = "2026_12_W04"               # the same week in the name of a complete pack
REQUIRED = "2026_DEC_04"                        # a pack name from the week the vocabulary plan is owed (appliesFrom in the rules file)
# What a pack needs from the registry: six detailed activities under six different Worksheet(HM)
# families, and one more family used by its broad code. Named here by the IDs that usually play them.
ROLES = ("VOC-03", "WRT-01", "SPL-01", "SPL-02", "SPK-01", "WRT-02")
BROAD = "A12"


def cast(registry=None):
    """role → (activity ID, family) for the synthetic packs, chosen from the registry as it is now.

    A role keeps its usual ID while that ID is active. Retiring an ID, retiring its family or moving
    it to another family is a normal registry change: the role then goes to another active activity,
    so the synthetic packs stay valid and CI keeps testing the checker, not the registry of one day.
    """
    registry = REGISTRY if registry is None else registry
    families = [x["id"] for x in registry.get("family", []) if x.get("status") != "retired"]
    live = [x for x in registry.get("detail", []) if x.get("status") != "retired" and x.get("primaryFamily") in families
            and not x.get("paragraph") and not x.get("paragraphPrecursor")]
    chosen, used = {}, {"ids": set(), "families": set(), "names": set()}

    def give(role, x):
        chosen[role] = (x["id"], x["primaryFamily"])
        used["ids"].add(x["id"]), used["families"].add(x["primaryFamily"]), used["names"].add(x["name"].strip().casefold())

    def free(x):
        return x["id"] not in used["ids"] and x["primaryFamily"] not in used["families"] and x["name"].strip().casefold() not in used["names"]

    for role in ROLES:                          # the usual IDs first, so that a stand-in never takes the family of one of them
        usual = next((x for x in live if x["id"] == role), None)
        if usual is not None and free(usual):
            give(role, usual)
    def fill(roles):
        """Give each open role an activity, in registry order. Taking the first free one is not enough: it can
        use up a family or a name that a later role needs, so a choice that leaves a role empty is taken back."""
        if not roles:
            return True
        if len({x["primaryFamily"] for x in live if free(x)}) < len(roles):
            return False
        for x in live:
            if free(x):
                kept = dict(chosen), {k: set(v) for k, v in used.items()}
                give(roles[0], x)
                if fill(roles[1:]):
                    return True
                chosen.clear(), chosen.update(kept[0]), used.update(kept[1])
        return False

    if not fill([r for r in ROLES if r not in chosen]):
        # The usual IDs themselves can stand in the way. Before giving up, look for any six that fit.
        chosen.clear(), used.update(ids=set(), families=set(), names=set())
        if not fill(list(ROLES)):
            raise RuntimeError("the registry has fewer than six active families with an active detailed activity: the synthetic packs cannot be built")
        chosen = {role: chosen[role] for role in ROLES}
    broad = next((f for f in [BROAD, *families] if f in families and f not in used["families"]), None)
    if broad is None:
        raise RuntimeError("the registry has no seventh active family: the synthetic packs cannot be built")
    chosen[BROAD] = (broad, broad)
    return chosen


CAST = cast()


def same_name_pair():
    """Two active activities that carry one name under two skills, taken from the registry as it is
    now, so that retiring or renaming one of them does not break the test that needs such a pair."""
    registry = REGISTRY
    seen = {}
    for x in registry.get("detail", []):
        if x.get("status") != "retired":
            first = seen.setdefault(x["name"].strip().casefold(), x)
            if first is not x and first["skill"] != x["skill"]:
                return [(first["id"], first["primaryFamily"]), (x["id"], x["primaryFamily"])]
    return None


def sibling(of):
    """Another active activity of the same family as `of`, under another name: two exercises, one family.
    Taken from the registry as it is now; None when there is no such activity."""
    live = [x for x in REGISTRY.get("detail", []) if x.get("status") != "retired"]
    own = next((x for x in live if x["id"] == of), None)
    return next(((x["id"], x["primaryFamily"]) for x in live if own and x["id"] != of and x["primaryFamily"] == own["primaryFamily"]
                 and x["name"].strip().casefold() != own["name"].strip().casefold()), None)


SAME_NAME = same_name_pair()
SIBLING = sibling(CAST["WRT-02"][0])            # for the pack with enough exercise types but few families
# Every ID a pack can record, with the family it is recorded under. `kind` below is the role, never the ID.
RECORDED = {**{i: (i, f) for i, f in [*(SAME_NAME or []), *([SIBLING] if SIBLING else [])]}, **CAST}
KOREAN = {"role": "meaning in Korean", "font": "Droid Sans Fallback Regular", "size": 12, "color": "#000000"}
TOKENS = [{"role": r, "font": f, "size": s, "color": c} for r, f, s, c in (
    ("topic header", "NimbusSans-Regular", 10, "#000000"),
    ("classwork label", "NimbusSans-Bold", 12, "#000000"), ("homework label", "NimbusSans-Bold", 12, "#C22126"),
    ("title", "NimbusSans-Bold", 24, "#000000"), ("homework title", "NimbusSans-Bold", 24, "#C22126"),
    ("body", "NimbusSans-Regular", 14, "#000000"), ("word", "NimbusSans-Bold", 14, "#000000"),
    ("instruction", "NimbusSans-Regular", 12, "#000000"), ("footer", "NimbusSans-Regular", 10, "#000000"))]


def picture(path, word, fault=None):
    """A distinct coloured shape per word, with a white margin; large enough to print at 300 ppi."""
    rnd = random.Random(word)
    size = 300 if fault == "small" else 640
    img = Image.new("RGB", (size, size), "white")
    if fault != "blank":
        draw = ImageDraw.Draw(img)
        reach = size / 2 if fault == "cropped" else size * 0.38
        corners = rnd.randint(3, 8)
        pts = [(size / 2 + math.cos(2 * math.pi * i / corners) * reach * rnd.uniform(0.45, 1),
                size / 2 + math.sin(2 * math.pi * i / corners) * reach * rnd.uniform(0.45, 1)) for i in range(corners)]
        draw.polygon(pts, fill=tuple(rnd.randint(30, 200) for _ in range(3)), outline=(20, 20, 20))
        x, y, r = (rnd.uniform(0.25, 0.75) * size for _ in range(2)), None, rnd.uniform(0.05, 0.11) * size
        x, y = x
        draw.ellipse((x - r, y - r, x + r, y + r), fill=tuple(rnd.randint(60, 230) for _ in range(3)))
        if fault == "cropped":
            draw.rectangle((0, size * 0.3, size * 0.1, size * 0.7), fill=(40, 40, 40))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


class Pack:
    def __init__(self, folder, unit, fault):
        self.folder = Path(folder)
        # "af" is the clean A–F pack, "af-…" one of its faults, "af+…" a fault of the complete pack built on it.
        self.af = isinstance(fault, str) and (fault == "af" or fault.startswith(("af-", "af+")))
        self.complete = self.af or (isinstance(fault, str) and fault.startswith("cp"))
        self.fault = None if fault in ("cp", "af") else fault[3:] if self.complete and fault.startswith(("cp+", "af+")) else fault
        self.tiers = {k: v["coreWords"] for k, v in AF["levels"].items()} if self.af else LEVELS
        self.label = {k: k for k in self.tiers} if self.af else LABEL
        self.stem, self.words = UNITS[unit]
        year, _, week, *topic = self.stem.split("_")
        self.cname = f"{year}_01_W{week}_{'_'.join(topic)}_Complete_Pack_Revised.pdf"       # the complete pack: numeric month, week of the month
        self.unit, self.topic = unit, TOPICS[unit]
        self.art = self.stem + "_Illustration_Pack"
        self.docs, self.segments, self.levels = {}, [], {}
        # All answer keys in one segment after the activity material, each page marked with its level.
        self.keys_at_end = self.fault in ("cp-keys-at-end", "cp-shared-key-answer-missing", "cp-shared-key-page-without-level")
        self.turned, self.rotate, self.inline = None, [], []

    def is_(self, name):
        return self.fault == name

    # ---- the complete pack ------------------------------------------------------------
    def segment(self, file, label, sid, section, level=None, landscape=False, duplex="long-edge"):
        """Start a print segment. The split pack records its file and label only; the complete pack also
        its id, section, bookmark, orientation and duplex edge."""
        s = {"file": file, "label": label, "pages": []}
        if self.complete:
            s.update(id=sid, section=section, bookmark=label, orientation="landscape" if landscape else "portrait", duplex=duplex)
            if level:
                s["level"] = level
        self.segments.append(s)
        return s

    def teacher(self, file, purpose, title, lines, level=None):
        """A teacher-only page: no weekly topic header and no Name and Date line."""
        pg = self.docs.setdefault(file, fitz.open()).new_page(width=A4[0], height=A4[1])
        self.turned = None
        pg.insert_font(fontname="Fr", fontbuffer=fitz.Font("helv").buffer)
        pg.insert_font(fontname="Fb", fontbuffer=fitz.Font("hebo").buffer)
        self.segments[-1]["pages"].append({"kind": "normal", "purpose": purpose, **({"level": level} if level else {})})
        self.n = sum(len(s["pages"]) for s in self.segments if s["file"] == file)
        self.text(pg, (50, 100), title, 24, bold=True)
        for i, line in enumerate(lines):
            self.text(pg, (50, 150 + i * 22), line, 12)
        self.text(pg, (50, A4[1] - 30), FOOTER, 10)
        return pg

    def key_page(self, level, tasks):
        """Title and lines of the answer key of one level: every recorded answer, by page and exercise."""
        unmarked = level == "AB" and (self.is_("cp-teacher-page-not-marked") or self.is_("cp-key-copy-in-student-range"))
        # The answer left out of the A/B key is one that the key of C prints too: each key is read for its own level only.
        drop = self.words[5] if level == "AB" and (self.is_("cp-answer-missing-on-key") or self.is_("cp-shared-key-answer-missing")) else None
        lines = [f"Level {self.label[level]}. Synthetic placeholder notes for the teacher."]
        lines += [f"p.{t['page']} {t['purpose']}: " + ", ".join(it["answer"] for it in t["items"] if it["answer"] != drop) for t in tasks if "items" in t]
        return ("Solutions and Notes" if unmarked else KEY_TITLE), lines

    def key(self, file, levels):
        """The teacher-only answer key segment: of one level, or shared by several with one page each."""
        s = self.segment(file, " and ".join(self.label[x] for x in levels) + " Answer Key", "key-" + "-".join(levels), "answer-key", levels[0] if len(levels) == 1 else None)
        if len(levels) > 1:
            s["levels"] = list(levels)
        for level in levels:                    # in a shared segment the page says whose key it is
            self.answers(file, "answer-key", level, self.levels[level]["tasks"], level=level if len(levels) > 1 else None)

    def answers(self, file, purpose, key_of, tasks, level=None):
        """One answer page. A teacher page may use colour: the rule for standard pages is not for it."""
        pg = self.teacher(file, purpose, *self.key_page(key_of, tasks), level=level)
        pg.draw_line((50, 112), (545, 112), color=BLUE, width=2)

    def blank_back(self, file):
        if self.is_("blank-back-missing"):      # the export lost the blank page; the manifest still lists it
            self.segments[-1]["pages"].append({"kind": "blank"})
        else:
            self.page(file, kind="blank")

    # ---- drawing helpers -------------------------------------------------------------
    def page(self, file, kind="normal", purpose="other", level=None, title=None, landscape=False, label=None, first=False, stored_upright=False):
        doc = self.docs.setdefault(file, fitz.open())
        w, h = (A4[1], A4[0]) if landscape else A4
        if self.is_("letter-size") and purpose == "classwork":
            w, h = 612, 792
        # Some programs save a landscape page as an upright page plus "turn it a quarter when shown".
        # Such a page is drawn here in its stored, upright space and turned just before saving.
        pg = doc.new_page(width=h, height=w) if stored_upright else doc.new_page(width=w, height=h)
        self.turned = pg if stored_upright else None
        if stored_upright:
            self.rotate.append((file, pg.number))
        pg.insert_font(fontname="Fr", fontbuffer=fitz.Font("helv").buffer)
        pg.insert_font(fontname="Fb", fontbuffer=fitz.Font("hebo").buffer)
        if self.is_("korean-meaning-lines"):
            pg.insert_font(fontname="Fk", fontbuffer=fitz.Font("korea").buffer)
        decl = {"kind": kind, "purpose": purpose}
        if level:
            decl["level"] = level
        if landscape:
            decl["orientation"] = "landscape"
        if title:
            decl["title"] = title
        if kind.startswith("menu"):             # a role-play prop: full colour is allowed, and it carries no page header
            decl["mode"] = "activity"
        if purpose == "left out":               # the manifest does not say what the page is for
            del decl["purpose"]
        self.segments[-1]["pages"].append(decl)
        self.n = sum(len(s["pages"]) for s in self.segments if s["file"] == file)      # page number as planned
        if kind == "blank":
            if self.is_("blank-has-footer"):
                self.text(pg, (50, h - 30), FOOTER, 10)
            if self.is_("blank-has-hairline"):
                pg.draw_line((50, 400), (545, 400), color=(0.6, 0.6, 0.6), width=0.4)
            if self.is_("blank-has-white-text"):
                self.text(pg, (50, 400), "BLANK PAGE", 10, color=(1, 1, 1))
            return pg
        if label and self.is_("homework-label-on-classwork") and purpose == "classwork":
            label = "HOMEWORK"
        # The header every student page shares: the weekly topic, small, and Name / Date on one line at the upper right.
        on_turned = stored_upright and purpose == "vocabulary"
        if first and (self.is_("topic-missing") or self.is_("name-date-missing")):
            pg.draw_rect(fitz.Rect(50, 72, 545, 73), color=None, fill=BLACK)      # a thin divider is not an unreadable header: the page still fails
        if first and self.is_("topic-as-outlines"):        # the header saved as outlines: filled letter shapes, no text to read
            for i in range(9):
                pg.draw_rect(fitz.Rect(50 + i * 7, 33, 55 + i * 7, 40), color=None, fill=BLACK)
        elif not kind.startswith("menu") and purpose != "left out" and not (first and self.is_("topic-missing")):
            moved, bigger = (first and self.is_("topic-moved")) or (on_turned and self.is_("turned-topic-moved")), first and self.is_("topic-size-varies")
            # "topic-shortened": only the last word of a topic of several words, so the header is there but not surely this week's
            self.text(pg, (50, 48 if moved else 40), self.topic.split()[-1] if first and self.is_("topic-shortened") else self.topic, 11 if bigger else 10)
        if purpose in ("vocabulary", "classwork", "homework") and not (first and self.is_("name-date-missing")):
            if first and self.is_("name-date-as-picture"):          # the line placed as a picture of itself: nothing to read
                pg.insert_image(fitz.Rect(300, 44, 324, 68), filename=str(self.folder / self.art / "extra_talk_prompt.png"))
            elif first and self.is_("name-date-two-lines"):
                self.text(pg, (300, 60), "Name: ____________", 12)
                self.text(pg, (300, 78), "Date: ____________", 12)
            elif first and self.is_("name-date-without-rule"):      # the two words, with nothing that marks them as fields
                self.text(pg, (300, 60), "Name                              Date", 12)
            elif first and self.is_("name-date-at-foot"):           # the fields are on the page, but not in the header
                self.text(pg, (300, h - 60), NAME_DATE, 12)
            elif first and self.is_("name-date-drawn-rule"):        # a template that draws the writing line instead of typing underscores
                for x, word in ((300, "Name"), (430, "Date")):
                    self.text(pg, (x, 60), word, 12)
                    pg.draw_line((x + fitz.get_text_length(word, fontname="helv", fontsize=12) + 4, 61), (x + 115, 61), color=BLACK, width=0.8)
            else:
                left = (first and self.is_("name-date-left")) or (on_turned and self.is_("turned-name-date-left"))
                self.text(pg, (135 if left else 300, 60), NAME_DATE, 12)
        if label:
            hw = label == "HOMEWORK"
            red_label = (hw and not self.is_("homework-label-black") and not (first and self.black_label)) or (not hw and self.is_("classwork-label-red"))
            if not (first and (self.is_("homework-label-missing") or self.is_("homework-word-only-in-sentence") or self.is_("homework-word-bold-in-sentence"))):
                self.text(pg, (50, 60), label, 13 if first and self.is_("label-size-varies") else 12, bold=True, color=RED if red_label else BLACK)
            if first and self.is_("homework-word-bold-in-sentence"):     # the same, with the word set in bold
                x = 50
                for part, bold in (("Please finish this ", False), ("HOMEWORK", True), (" page at home.", False)):
                    self.text(pg, (x, 60), part, 12, bold=bold, color=RED)
                    x += fitz.get_text_length(part, fontname="hebo" if bold else "helv", fontsize=12)
            if first and self.is_("homework-word-only-in-sentence"):     # the word is on the page, the label is not
                self.text(pg, (50, 60), "Please finish this HOMEWORK page at home.", 12, bold=True, color=RED)
        if title:
            shown = title + " (v2)" if first and self.is_("homework-title-changed") else title
            self.text(pg, (50, 100), shown, 24, bold=True, color=RED if purpose == "homework" and not self.is_("homework-title-black") else BLACK)
        self.text(pg, (50, h - 30), FOOTER, 10)
        return pg

    def text(self, pg, at, s, size=14, bold=False, color=BLACK, font=None):
        font = font or ("helv" if self.is_("font-not-embedded") and size == 14 else ("Fb" if bold else "Fr"))
        if self.turned is pg:                   # the place as seen by the reader → the stored space of a page saved turned
            pg.insert_text((at[1], pg.rect.height - at[0]), s, fontname=font, fontsize=size, color=color, rotate=90)
        else:
            pg.insert_text(at, s, fontname=font, fontsize=size, color=color)

    def image(self, pg, rect, word, level):
        path = self.folder / self.art / (word + ".png")
        if self.turned is pg:                   # the same place, in the stored space of a page saved turned
            pg.insert_image(fitz.Rect(rect.y0, pg.rect.height - rect.x1, rect.y1, pg.rect.height - rect.x0), filename=str(path), rotate=90)
            return
        if self.is_("picture-stretched") and word == self.words[0]:
            rect = fitz.Rect(rect.x0, rect.y0, rect.x1 + rect.width * 0.5, rect.y1)
            pg.insert_image(rect, filename=str(path), keep_proportion=False)
        elif self.is_("picture-off-page") and word == self.words[0]:
            pg.insert_image(fitz.Rect(-40, rect.y0, -40 + rect.width, rect.y1), filename=str(path))
        elif not (self.is_("picture-missing-on-page") and word == self.words[1]):
            pg.insert_image(rect, filename=str(path))
        if self.is_("picture-covered") and word == self.words[0]:
            pg.draw_rect(fitz.Rect(rect.x0, rect.y0, rect.x0 + rect.width * 0.6, rect.y1), color=None, fill=(1, 1, 1))

    # ---- pages -----------------------------------------------------------------------
    def vocabulary(self, file, level, words, n, total):
        title = "Vocabulary" + (f" {n}/{total}" if total > 1 else "")
        # Some programs save a page turned a quarter and mark it "show upright": the reader sees the same page.
        pg = self.page(file, purpose="vocabulary", level=level, title=title, label="CLASSWORK", stored_upright=level == "C" and self.fault in TURNED)
        printed = [w for w in words if not (self.is_("word-missing-on-page") and level == "DE" and w == words[-1])]
        # Picture above the word (A/B; A and B of A–F); every other level, picture to the left.
        if level in ("AB", "A", "B"):
            for i, w in enumerate(words):
                x, y = 60 + (i % 2) * 250, 140 + (i // 2) * 210
                side = 120 if self.is_("vocabulary-picture-size-varies") and i == 0 else 150
                self.image(pg, fitz.Rect(x, y, x + side, y + side), w, level)
                if w in printed:
                    above = (self.is_("vocabulary-word-above-picture") or self.is_("af-a-word-above-picture") and level == "A" or self.is_("af-b-word-above-picture") and level == "B") and i == 0
                    self.text(pg, (x + 20, y - 8 if above else y + (80 if self.is_("text-on-picture") and i == 0 else 178)), w, 14, bold=True)
        else:
            dense = level == "C" or len(words) > 6     # more than six words on a page: smaller pictures, closer rows
            step = 62 if dense else 100
            side = 54 if dense else 90
            for i, w in enumerate(words):
                y = 130 + i * step
                wrong = (self.is_("vocabulary-picture-right") or self.is_("turned-vocabulary-picture-right")) and level == "C" or any(self.is_(f"af-{k.lower()}-picture-right") and level == k for k in "CDEF")
                x = 440 if wrong and i == 0 else 50
                self.image(pg, fitz.Rect(x, y, x + side, y + side), w, level)
                if w in printed:
                    self.text(pg, (160, y + 22), w, 14, bold=True)
                if self.is_("korean-meaning-lines"):        # real Korean text in a font that has the letters: must pass
                    self.text(pg, (160, y + 42), f"가상 뜻풀이 {i + 1}", 12, font="Fk")
                else:
                    self.text(pg, (160, y + 42), "placeholder 뜻" if self.is_("missing-glyph") and i == 0 else f"placeholder meaning line {i + 1}", 12)

    def exercise(self, file, level, words, purpose, title, kind, note=None):
        """One exercise page. Returns the task record with its answer data."""
        hw = purpose == "homework"
        first = hw and not self.homework_started
        self.homework_started = self.homework_started or hw
        pg = self.page(file, purpose=purpose, level=level, title=title, label="HOMEWORK" if hw else "CLASSWORK", first=first)
        page = self.n
        if not hw and kind == "VOC-03" and self.is_("newspaper-mode-page"):      # declared a newspaper page, with a pale block
            self.segments[-1]["pages"][-1]["mode"] = "newspaper"
            pg.draw_rect(fitz.Rect(50, 640, 300, 700), color=None, fill=PALE)
        if not hw and kind == "VOC-03":         # a sentence that names the other label is not a label
            self.text(pg, (50, 600), "Then finish the HOMEWORK pages at home.", 12)
        (typ, fam), bank, items, open_ended = RECORDED[kind], None, [], False
        some = words[-5:]                       # each level practises its own words
        if kind in ("VOC-03", "WRT-01"):
            bank = list(some)
            printed_bank = bank + ["zebra"] if self.is_("word-bank-untaught") and hw else bank
            if self.is_("word-bank-untaught") and hw:
                bank = printed_bank
            if self.is_("word-bank-duplicate") and hw:
                bank = bank + bank[:1]
            if self.is_("word-bank-not-printed") and hw:
                bank = bank + words[:1]
            pg.draw_rect(fitz.Rect(45, 160, 550, 195), color=BLACK, width=1)
            line = "   ".join(printed_bank)
            if self.is_("box-overflow") and hw:
                line = "   ".join(printed_bank * 3)
            self.text(pg, (55, 183), line, 14)
            for i, w in enumerate(some):
                prompt = f"{i + 1}. It has {len(w)} letters and begins with {w[0]}: ____________"
                if kind == "WRT-01":
                    prompt = f"{i + 1}. Write the word that ends with {w[-1]} ({len(w)} letters): ____________"
                if self.is_("answer-in-prompt") and hw and i == 0:
                    prompt = f"{i + 1}. Write the word {w} here: ____________"
                self.text(pg, (50, 240 + i * 60), prompt, 14)
                items.append({"prompt": prompt, "answer": w})
        elif kind == "SPL-01":
            for i, w in enumerate(some):
                prompt = f"{i + 1}. Fill in the missing letters: " + " ".join("_" if c in "aeiou" else c for c in w)
                self.text(pg, (50, 200 + i * 60), prompt, 14)
                items.append({"prompt": prompt, "answer": w})
        elif kind == "SPL-02":
            for i, w in enumerate(some):
                prompt = f"{i + 1}. Unscramble: " + " ".join(reversed(w)) + "  ____________"
                self.text(pg, (50, 200 + i * 60), prompt, 14)
                items.append({"prompt": prompt, "answer": w})
        else:                                   # speaking and writing pages have no single answer
            open_ended = True
            group = "" if self.is_("same-page-two-levels") else f"Set {level}. "
            self.text(pg, (50, 180), group + (note or "Talk or write about the picture words. Use your own ideas."), 12)
            for i in range(6):
                pg.draw_line((50, 260 + i * 70), (545, 260 + i * 70), color=BLACK, width=0.7)
            if kind == "SPK-01" and not hw:     # a planned picture beyond the core words: a speaking prompt
                self.prompt_pages.append(page)
                if not self.is_("extra-asset-not-placed"):
                    pg.insert_image(fitz.Rect(430, 640, 530, 740), filename=str(self.folder / self.art / "extra_talk_prompt.png"))
        if first:
            if self.is_("text-off-page"):
                self.text(pg, (430, 560), "this sentence is far too long for the page", 14)
            if self.is_("text-outside-page"):
                self.text(pg, (700, 560), "a line placed beside the paper", 14)
            if self.is_("text-overlap"):
                self.text(pg, (50, 246), "1. A second line printed on top of the first one", 14)
            if self.is_("font-shrunk"):
                self.text(pg, (50, 640), "label squeezed into a smaller size", 8)
            if self.is_("text-covered"):
                pg.draw_rect(fitz.Rect(45, 225, 400, 250), color=None, fill=(1, 1, 1))
            if self.is_("text-near-edge"):
                self.text(pg, (6, 700), "note in the margin", 10)
            if self.is_("color-on-standard-page"):
                pg.draw_line((50, 725), (545, 725), color=BLUE, width=2)
            if self.is_("inline-picture"):      # a picture written into the page itself, not stored as an object of the file
                self.inline.append((file, pg.number))
        task = {"page": page, "type": typ, "family": fam, "purpose": title}
        if kind == "SPL-01":
            task["answersAreCoreWords"] = True
            if self.is_("answer-not-taught"):
                items[0]["answer"] = "zebra"
        if kind == "VOC-03":
            task["oneToOne"] = True
            if self.is_("answer-repeated"):
                items[1]["answer"] = items[0]["answer"]
        if open_ended:
            task["openEnded"] = True
        else:
            task["items"] = items
            if bank is not None:
                task["wordBank"] = bank
        return task

    def cards(self, file, level, title, n=8):
        in_body = self.is_("topic-in-body-only") and level == "AB"      # the topic is printed, but not as a header
        left_out = (self.is_("page-purpose-left-out") or in_body) and level == "AB"
        pg = self.page(file, kind="cutout", purpose="left out" if left_out else "activity", level=level, title=title)
        for i in range(n):
            x, y = 50 + (i % 2) * 250, 140 + (i // 2) * 160
            pg.draw_rect(fitz.Rect(x, y, x + 230, y + 140), color=BLACK, width=1, dashes="[4 3] 0")
            self.text(pg, (x + 20, y + 75), f"Card {i + 1}: placeholder prompt", 12)
            if in_body and i == 6:
                self.text(pg, (x + 20, y + 105), self.topic, 12)

    # ---- the pack --------------------------------------------------------------------
    def build(self):
        ws = self.cname if self.complete else self.stem + "_Worksheet.pdf"
        faults = {"blank": "picture-blank", "cropped": "picture-cropped", "small": "picture-low-resolution"}
        for i, w in enumerate(self.words):
            picture(self.folder / self.art / (w + ".png"), w, next((k for k, v in faults.items() if self.is_(v)), None) if i == 0 else None)
        picture(self.folder / self.art / "extra_talk_prompt.png", "extra talk prompt")
        self.prompt_pages = []
        self.black_label = self.is_("exception-recorded") or self.is_("exception-without-reason")
        if self.complete:
            self.segment(ws, "Teacher Guide", "guide", "teacher-guide")
            self.teacher(ws, "teacher-guide", "Teacher Guide", [
                "General Teacher Guide. Synthetic placeholder text.", "Print each range on its own. Teacher-only pages are never handed to students."])
            self.teacher(ws, "teacher-guide", "Teacher Guide: Lesson Sequence", [f"Step {i + 1}: placeholder teaching step." for i in range(5)]
                         + ["Challenge Words are optional: a role label may stand on a teacher page."] * self.is_("cp-role-label-in-teacher-guide"))
            if self.is_("cp-parent-note"):
                self.teacher(ws, "teacher-guide", "Parent Note", ["A message for the family, wrongly placed in the Teacher Guide."])
        for level, count in self.tiers.items():
            # Two A–F levels have the same number of words: E takes the later ones, so its pages are its own.
            words = self.words[1:count + 1] if self.af and level == "E" else self.words[:count]
            if self.is_("five-words") and level == "AB":
                words = words[:5]
            if self.is_("af-three-words") and level == "A":
                words = words[:3]
            self.segment(ws, self.label[level] + (" Student Pages" if self.complete else ""), "student-" + level, "student", level)
            groups = [words] if level != "DE" and not (self.af and count > 10) else [words[:6], words[6:]]
            if self.is_("de-split-7-5") and level == "DE" or self.is_("af-f-split-7-5") and level == "F":
                groups = [words[:7], words[7:]]
            self.homework_started = False
            # In the complete pack the cards are shared activity material: once, in their own print segment.
            cut = (level == "AB" or (level == "C" and self.unit == "float")) and not self.complete
            # One vocabulary page and one exercise come first, so the cut-out sheet is the third
            # page of its segment: an odd page. The fault adds a page in front of it.
            pad = cut and self.is_("cutout-on-even")
            for n, g in enumerate(groups, 1):
                self.vocabulary(ws, level, g, n, len(groups))
            tasks = [self.exercise(ws, level, words, "classwork", "Match the Meaning", "VOC-03")]
            if pad:
                tasks.append(self.exercise(ws, level, words, "classwork", "Draw and Say", "WRT-02" if self.is_("three-families") else "A12", "Draw one word. Say what it is."))
            if cut:
                self.cards(ws, level, "Speaking Cards")
                if not self.is_("blank-back-missing"):
                    self.page(ws, kind="blank")
                else:                               # the export lost the blank page; the manifest still lists it
                    self.segments[-1]["pages"].append({"kind": "blank"})
            tasks.append(self.exercise(ws, level, words, "classwork", "Ask and Answer", "SPK-01"))
            if (self.is_("role-label-on-student-page") and level == "AB") or (self.is_("af-role-label-on-student-page") and level == "F"):
                self.text(self.docs[ws][-1], (50, 640), "Challenge Words: placeholder list", 14)     # a private role label printed for the learner
            if self.af:
                # Eight instructional pages for every level, two of them homework: the vocabulary page or pages,
                # then classwork up to six pages. A level with two vocabulary pages has one exercise fewer.
                first = level == "A"
                tasks.append(self.exercise(ws, level, words, "classwork", "Remember the Words", "WRT-01"))
                if not (first and (self.is_("af-seven-student-pages") or self.is_("af-three-homework-pages"))):
                    tasks.append(self.exercise(ws, level, words, "classwork", "My Sentences", "WRT-02"))
                if len(groups) == 1:
                    tasks.append(self.exercise(ws, level, words, "classwork", "Draw and Say", "A12", "Draw one word. Say what it is."))
                if first and self.is_("af-nine-student-pages"):
                    tasks.append(self.exercise(ws, level, words, "classwork", "Say It Again", "SPK-01"))
                if level == "F" and (self.is_("af-ten-pages-recorded") or self.is_("af-ten-pages-unrecorded")):
                    longer = [self.exercise(ws, level, words, "classwork", "Draw and Say", "A12", "Draw one word. Say what it is."),
                              self.exercise(ws, level, words, "classwork", "Say It Again", "SPK-01")]
                    tasks += longer
                    if self.is_("af-ten-pages-recorded"):
                        self.extension = {"reason": "The longer text of this synthetic level needs its own pages.",
                                          "addedPages": [{"page": t["page"], "use": u} for t, u in zip(longer, ("reading", "reasoning"))]}
            if level == "AB" and self.is_("cp-teacher-label-on-student-page"):      # an answer page exported into the student range, declared classwork
                self.page(ws, purpose="classwork", level=level, title=KEY_TITLE, label="CLASSWORK")
            if level == "AB" and self.is_("cp-answer-page-in-student-range"):       # the same, declared as what it is
                self.teacher(ws, "answer-key", KEY_TITLE, ["Answers placed inside the student print range."])
            if self.is_("same-name-pair"):          # one activity name filed under two skills
                tasks.append(self.exercise(ws, level, words, "classwork", "Same Name One", SAME_NAME[0][0], "Do the activity in the first way."))
                tasks.append(self.exercise(ws, level, words, "classwork", "Same Name Two", SAME_NAME[1][0], "Do the activity in the second way."))
            plan = [("Remember the Words", "WRT-01"), ("Missing Letters", "SPL-01"), ("Unscramble", "SPL-02"), ("My Sentences", "WRT-02")]
            if self.af:
                plan = [("Missing Letters", "SPL-01"), ("Unscramble", "SPL-02")]
                if level == "A" and self.is_("af-three-homework-pages"):       # still eight pages, but three of them homework
                    plan.append(("My Sentences", "WRT-02"))
                if level == "A" and self.is_("af-one-homework-page"):          # eight pages, one of them homework
                    plan.pop()
                    tasks.append(self.exercise(ws, level, words, "classwork", "Say It Again", "SPK-01"))
            if self.is_("three-homework-pages"):
                plan = plan[:3]
            if self.is_("five-families"):
                plan[3] = ("Remember Again", "WRT-01")
            if self.is_("three-families"):          # four different exercises, but only three Worksheet(HM) families
                plan = [("Remember the Words", "VOC-03"), ("Talk at Home", "SPK-01"), ("My Sentences", "WRT-02"), ("More Sentences", SIBLING[0])]
            if self.is_("three-task-types"):
                plan = [("Remember the Words", "VOC-03"), ("Remember Again", "VOC-03"), ("Talk at Home", "SPK-01"), ("Talk Again", "SPK-01")]
            homework = []
            for title, kind in plan:
                if self.is_("homework-duplicate") and title == "Unscramble":
                    title, kind = "Missing Letters", "SPL-01"
                t = self.exercise(ws, level, words, "homework", title, kind)
                tasks.append(t)
                homework.append({"page": t["page"], "purpose": title if not self.is_("homework-duplicate") else title + str(t["page"])})
            if self.is_("answer-outside-bank"):
                next(t for t in tasks if "wordBank" in t)["items"][0]["answer"] = self.words[-1] if level != "DE" else "zebra"
            if self.is_("prompt-not-printed"):
                next(t for t in tasks if "items" in t)["items"][0]["prompt"] = "1. A question that was edited after the answer data was written"
            if self.is_("task-without-answer-data"):
                del next(t for t in tasks if "items" in t)["items"]
            if self.is_("homework-page-without-task"):
                tasks.pop()
            if self.is_("task-page-missing"):
                tasks[0]["file"] = self.stem + "_Teacher_Guide.pdf"
            if self.is_("homework-task-in-other-file") and level == "AB":
                tasks[-1]["file"] = self.stem + "_Roleplay.pdf"      # same page number, but of the other PDF
            if self.is_("vocabulary-page-unmarked"):
                self.segments[-1]["pages"][0]["purpose"] = "other"
            marked = [p for p in self.segments[-1]["pages"] if p.get("purpose") == "homework"]
            if self.is_("homework-page-not-marked"):
                marked[0]["purpose"] = "classwork"
            if self.is_("exception-recorded") or self.is_("exception-without-reason"):
                marked[0]["allow"] = ["HW-02/homework-label-color"]
            if self.is_("exception-recorded"):
                marked[0]["allowReason"] = "synthetic: owner accepted a black label on this page"
            assets = {w: f"{self.art}/{w}.png" for w in words}
            if self.is_("picture-reused"):
                assets[words[1]] = assets[words[0]]
            if self.is_("picture-reused-other-spelling"):
                assets[words[1]] = f"{self.art}/./{words[0]}.png"
            self.levels[level] = {"coreWords": [{"word": w, "asset": assets[w]} for w in words],
                                  "vocabularyPages": groups, "homework": homework, "tasks": tasks}
            if self.complete:
                d = self.levels[level]
                d["moduleId"] = f"MOD-{self.unit}-{level}"
                if level == "F" and self.is_("af-ten-pages-recorded"):
                    d["pageExtension"] = self.extension
                for w in d["coreWords"]:
                    w["assetId"] = "AS-" + Path(w["asset"]).stem
                for i, t in enumerate(tasks, 1):
                    t.update(id=f"IT-{self.unit}-{level}-{i:02d}", languageTarget="uses the taught words in short sentences", cognitiveOperation="recall and match")
                if level == "AB" and self.is_("cp-key-copy-in-student-range"):      # the unlabelled key, once more among the student pages
                    self.answers(ws, "classwork", level, tasks, level=level)
                if not self.keys_at_end and not (level == "C" and self.is_("cp-answer-key-missing")):
                    self.key(ws, [level])
        files = [ws]
        if self.is_("role-label-in-split-teacher-guide"):       # a split pack's Teacher Guide is its own file; a role label may stand there
            guide = self.stem + "_Teacher_Guide.pdf"
            files.append(guide)
            self.segment(guide, "Teacher Guide", "guide", "teacher-guide")
            self.teacher(guide, "other", "Teacher Guide", ["General Teacher Guide. Synthetic placeholder text.",
                                                            "Challenge Words are optional: a role label may stand on a teacher page."])
        if self.unit == "restaurant" and not self.af:
            rp = ws if self.complete else self.stem + "_Roleplay.pdf"
            if not self.complete:
                files.append(rp)
            # Complete pack: the menu is landscape and flips on the short edge, the cards are portrait: two print segments.
            self.segment(rp, "Menu (role-play)" if self.complete else "Role-play", "activity-menu", "activity", landscape=True, duplex="short-edge")
            if self.is_("homework-task-in-other-file"):
                for i in range(10):
                    self.text(self.page(rp, level="AB", title=f"Role-play notes {i + 1}"), (50, 180), "Placeholder notes for the role-play.", 14)
            for kind, title in (("menu-front", "Menu - outside"), ("menu-back", "Menu - inside")):
                pg = self.page(rp, kind=kind, purpose="activity", title=title, landscape=True, stored_upright=kind == "menu-back")
                if kind == "menu-front":            # colour is allowed on activity material
                    pg.draw_line((60, 130), (780, 130), color=ORANGE, width=3)
                for i in range(5):
                    self.text(pg, (60, 170 + i * 50), f"Placeholder dish {i + 1} ........ {i + 2}.00", 14)
                if kind == "menu-front" and self.is_("menu-split"):
                    self.page(rp, kind="blank")
            together = self.is_("cp-mixed-orientation") or self.is_("cp-portrait-page-in-landscape-range")
            if self.complete and not together:
                self.segment(rp, "Order and Bill Cards", "activity-cards", "activity")
            self.cards(rp, None, "Order and Bill")
            if not self.complete:
                self.page(rp, kind="blank")
            else:
                self.blank_back(rp)
            if self.is_("cp-mixed-orientation"):        # the manifest says it as it is: upright pages in the landscape segment
                for decl in self.segments[-1]["pages"][-2:]:
                    decl["orientation"] = "portrait"
        elif self.complete and not self.af:
            self.segment(ws, "Speaking Cards", "activity-cards", "activity")
            self.cards(ws, None, "Speaking Cards")
            self.blank_back(ws)
        if self.af:
            # Activity material in three bands. A band is not a level: A and B share one, and so on.
            for band in AF["activityBands"]:
                if band == "EF" and self.is_("af-band-missing"):
                    continue
                s = self.segment(ws, f"Speaking Cards {band}", "activity-cards-" + band, "activity")
                if not (band == "CD" and self.is_("af-activity-without-band")):
                    s["band"] = "DE" if band == "CD" and self.is_("af-unknown-band") else band
                self.cards(ws, None, f"Speaking Cards {band}", n=len(AF["activityBands"][band]) + list(AF["activityBands"]).index(band) * 2)
                self.blank_back(ws)
            if self.is_("af-prop-shared-by-all-bands"):     # one prop for every band, said so: not a copy per band
                self.segment(ws, "Picture Dice", "activity-dice", "activity")["bands"] = list(AF["activityBands"])
                self.cards(ws, None, "Picture Dice", n=6)
                self.blank_back(ws)
        if self.is_("cp-card-sheet-twice-in-one-segment"):      # a second sheet of the same cards in the same print segment is not a level copy
            self.cards(ws, None, "Order and Bill" if self.unit == "restaurant" else "Speaking Cards")
            self.blank_back(ws)
        if self.is_("cp-shared-prop-duplicated"):       # the same card sheet printed again "for the next level"
            self.segment(ws, "Cards (copy for C)", "activity-cards-C", "activity")
            self.cards(ws, None, "Order and Bill" if self.unit == "restaurant" else "Speaking Cards")
            self.blank_back(ws)
        if self.keys_at_end:                            # all answer keys in one segment after the activity material
            self.key(ws, list(self.tiers))
        return files

    def finish(self, files):
        """Complete pack, once every page exists: final ranges, the print table of the guide, the bookmarks."""
        first = 1
        for s in self.segments:
            s["range"] = [first, first + len(s["pages"]) - 1]
            first += len(s["pages"])
        toc = []
        guide = self.docs[files[0]][0]              # the first page of the Teacher Guide carries the print table
        guide.insert_font(fontname="Fr", fontbuffer=fitz.Font("helv").buffer)
        for i, s in enumerate(self.segments):
            a, b = s["range"]
            if self.is_("cp-print-table-stale") and s["id"] == "student-C":     # the table was typed before a page was added
                a, b = a - 1, b - 1
            teacher = " (teacher only)" if s["section"] in ("teacher-guide", "answer-key") else ""
            self.text(guide, (50, 220 + i * 20), f"{s['bookmark']}: pages {a}-{b}, {s['orientation']}, {s['duplex']}{teacher}", 12)
            if self.is_("cp-print-table-stale") and s["id"] == "key-C":         # the right range, but on an answer key: only the guide's table counts
                real = next(x["range"] for x in self.segments if x["id"] == "student-C")
                key = self.docs[files[0]][s["range"][0] - 1]
                key.insert_font(fontname="Fr", fontbuffer=fitz.Font("helv").buffer)
                self.text(key, (50, 700), f"For student pages {real[0]}-{real[1]}.", 12)
            if not (self.is_("cp-bookmark-missing") and s["id"] == "student-C"):
                toc.append([1, s["bookmark"], s["range"][0] + (1 if self.is_("cp-bookmark-stale") and s["id"] == "student-C" else 0)])
        self.docs[files[0]].set_toc(toc)

    def plan(self):
        """The recorded vocabulary plan of Core Principles §4.1: one target per core word, in the planning-default mix
        of its level. The first word of each level was taught before; the others are new. Placeholder text throughout."""
        def target(word, role, first):
            return {"id": word + ".n.01", "word": word, "lemma": word, "sense": "synthetic sense of " + word, "pos": "noun", "instructionalRole": role,
                    "provenance": "book", "sourceLocation": "synthetic source, p. 1", "difficultyRationale": "synthetic rationale, not a judgement",
                    "expectedOutcome": {"core": "recall", "topic": "comprehension", "challenge": "recognition"}[role],
                    "spellingRequired": role == "core", "assessmentEligible": role not in PLAN["optionalRoles"],
                    **({"status": "review", "reviewHistory": [{"pack": "synthetic earlier pack 1"}]} if first else {"status": "new"})}
        levels = {}
        for level, d in self.levels.items():
            words = [w["word"] for w in d["coreWords"]]
            mix = (AF if self.af else PLAN)["planningMix"][level]
            roles = [r for r in PLAN["roles"] for _ in range(mix[r])]
            roles += [PLAN["roles"][0]] * (len(words) - len(roles))
            levels[level] = {"targets": [target(w, r, i == 0) for i, (w, r) in enumerate(zip(words, roles))]}
        plan = {"version": "1", "comparedPacks": ["synthetic earlier pack 1", "synthetic earlier pack 2"], "levels": levels}
        if self.af:
            a = levels["A"]["targets"]
            changes = {
                "af-history-unknown": lambda: a[1].update(status="unknown"),                       # not verified, and said so
                "af-unknown-history-with-packs": lambda: a[1].update(status="unknown", reviewHistory=[{"pack": "synthetic earlier pack 1"}]),
                "af-plan-mix-differs": lambda: a[1].update(instructionalRole="topic", spellingRequired=False),
            }
            if self.fault in changes:
                changes[self.fault]()
            return plan
        ab, c, de = (levels[k]["targets"] for k in ("AB", "C", "DE"))
        changes = {
            "plan-target-missing": lambda: ab.pop(1),
            "plan-challenge-assessed": lambda: de[-1].update(assessmentEligible=True),
            "plan-review-without-history": lambda: ab[0].pop("reviewHistory"),
            "plan-id-two-senses": lambda: c[0].update(sense="another synthetic sense"),
            "plan-rationale-missing": lambda: ab[1].update(difficultyRationale=" "),
            "plan-mix-differs": lambda: ab[1].update(instructionalRole="topic", spellingRequired=False),
            "plan-mix-reason-recorded": lambda: (ab[1].update(instructionalRole="topic", spellingRequired=False),
                                                 levels["AB"].update(mixReason="synthetic: the source has few high-utility words")),
            "plan-topic-spelling": lambda: ab[-1].update(spellingRequired=True),
            "plan-study-slot-from-topic": lambda: ab[2].update(provenance="topic"),
            "cp-plan-topic-word-standalone": lambda: ab[2].update(provenance="topic"),
        }
        if self.fault in changes:
            changes[self.fault]()
        return plan

    def rename(self, name):
        """The name the export is saved under: the fault that is a wrong file name."""
        if self.is_("bad-file-name"):
            return name.replace("_JAN_", "_jan_").replace("_01_W", "_1_W")
        if self.is_("plan-missing-when-required") or self.is_("plan-recorded-when-required"):
            if self.complete:                                   # numeric month and W-week: the name shape of a complete pack
                return re.sub(r"^\d{4}_\d{2}_W\d{2}", REQUIRED_COMPLETE, name)
            return name.replace(self.stem[:11], REQUIRED)       # the same pack, dated in the week the plan is owed
        for fault, (old, new) in {"cp-bad-month": (r"_01_W", "_13_W"), "cp-month-as-word": (r"_01_W", "_JAN_W"), "cp-bad-week": (r"_W0\d_", "_W06_"),
                                  "cp-week-without-w": (r"_W(0\d)_", r"_\1_"), "cp-bad-status": ("Revised", "Final"), "cp-two-statuses": ("_Revised", "_Revised_Verified"),
                                  "cp-no-status": ("_Revised", ""), "cp-status-mismatch": ("Revised", "Draft"), "cp-verified-without-evidence": ("Revised", "Verified"),
                                  "cp-verified-with-evidence": ("Revised", "Verified"), "cp-publication-without-rights": ("Revised", "Publication_Ready"),
                                  "cp-split-name": (r"^.*$", self.stem + "_Worksheet.pdf")}.items():
            if self.is_(fault):
                return re.sub(old, new, name)
        return name

    def break_manifest(self, m):
        """Faults of the complete pack that live in the manifest alone. The PDF stays the clean one."""
        seg = {s["id"]: s for s in m["printSegments"]}
        if self.af:
            changes = {
                "af-unknown-scheme": lambda: m.update(levelScheme="af-v9"),
                "af-scheme-not-declared": lambda: m.pop("levelScheme"),             # six levels read against the legacy three
                "af-band-on-student-segment": lambda: seg["student-A"].update(band="AB"),
                "af-level-on-activity-segment": lambda: seg["activity-cards-AB"].update(level="A"),
                "af-grade-as-level-key": lambda: m["levels"]["A"].update(grade="Pre-K"),
            }
            if self.fault in changes:
                changes[self.fault]()
            return
        ab, c = m["levels"]["AB"], m["levels"]["C"]
        proof = {"educationalReview": "synthetic", "technicalCheck": "synthetic", "artifactSha256": m["files"][0]["sha256"]}
        changes = {
            "cp-duplicate-item-id": lambda: c["tasks"][0].update(id=ab["tasks"][0]["id"]),
            "cp-item-id-missing": lambda: ab["tasks"][0].pop("id"),
            "cp-pack-id-missing": lambda: m["pack"].pop("id"),
            "cp-edition-missing": lambda: m["pack"].pop("edition"),
            "cp-dependency-missing": lambda: m["pack"].pop("dependency"),
            "cp-rights-not-a-status": lambda: m["pack"]["rights"].update(digital="probably fine"),
            "cp-duplicate-segment-id": lambda: seg["key-AB"].update(id="student-AB"),
            "cp-module-id-duplicate": lambda: c.update(moduleId=ab["moduleId"]),
            "cp-asset-id-missing": lambda: c["coreWords"][0].pop("assetId"),
            "cp-stale-range": lambda: seg["student-C"].update(range=[x - 1 for x in seg["student-C"]["range"]]),
            "cp-bookmark-not-named": lambda: seg["student-C"].update(bookmark=""),
            "cp-homework-on-teacher-page": lambda: ab["homework"][0].update(page=seg["key-AB"]["range"][0]),
            "cp-task-on-teacher-page": lambda: ab["tasks"][0].update(page=1),
            "cp-task-wrong-level": lambda: ab["tasks"][0].update(page=seg["student-C"]["range"][0]),
            "cp-facing-pair-wrong": lambda: m["spreads"][0].update(left=3, right=4),
            "cp-verified-without-evidence": lambda: m["pack"].update(lifecycle={"status": "Verified"}),
            "cp-verified-with-evidence": lambda: m["pack"].update(lifecycle={"status": "Verified", "evidence": proof}),
            "cp-publication-without-rights": lambda: m["pack"].update(distributionScope="freePublic", lifecycle={"status": "Publication_Ready", "evidence": {
                **proof, "rightsClearance": "synthetic", "distributionConditions": "synthetic"}}),
            "cp-grade-on-level": lambda: ab.update(grade="Grade 1"),
            "cp-cefr-on-task": lambda: ab["tasks"][0].update(cefr="A1"),
            "cp-grade-without-evidence": lambda: ab["tasks"][0].update(gradeSuitability=[{"jurisdiction": "KR", "grades": "1-2"}]),
            "cp-age-without-evidence": lambda: ab["tasks"][0].update(age={"min": 7, "max": 9}),
            "cp-target-missing": lambda: ab["tasks"][0].pop("cognitiveOperation"),
            "cp-guide-not-first": lambda: m["printSegments"].append(m["printSegments"].pop(0)),
            "cp-in-legacy-manifest": lambda: m.pop("schemaVersion"),
            "cp-shared-key-page-without-level": lambda: m["printSegments"][-1]["pages"][0].pop("level"),
            "cp-key-page-for-other-level": lambda: seg["key-AB"]["pages"][0].update(level="C"),
            # the key page is declared a blank page that is the A/B vocabulary page
            "cp-blank-teacher-page-as-vocabulary": lambda: seg["key-AB"]["pages"].__setitem__(0, {"kind": "blank", "purpose": "vocabulary", "level": "AB"}),
            "cp-menu-simplex": lambda: seg["activity-menu"].update(duplex="simplex"),
            # one illustration file under two asset IDs: the second word points at the first word's picture, spelled another way
            "cp-asset-two-spellings": lambda: [w.update(asset=str(Path(d["coreWords"][0]["asset"]).parent) + "/./" + Path(d["coreWords"][0]["asset"]).name)
                                               for d in m["levels"].values() for w in d["coreWords"][1:2]],
            # the blank back of the cards is declared the A/B vocabulary page, and the real one is no longer declared as such
            "cp-blank-page-as-vocabulary": lambda: (seg["activity-cards"]["pages"][-1].update(purpose="vocabulary", level="AB"),
                                                    next(p for p in seg["student-AB"]["pages"] if p.get("purpose") == "vocabulary").update(purpose="other")),
            "cp-two-files": lambda: m["files"].append({"name": m["files"][0]["name"].replace("_Complete_Pack_", "_Extra_Complete_Pack_"), "sha256": "c" * 64, "pages": 1}),
            # Not faults: the two targets are recorded apart, and "not assessed" is a valid answer.
            "cp-targets-differ": lambda: ab["tasks"][0].update(languageTarget="single words with picture support", cognitiveOperation="compare two cases and justify a choice",
                                                               prerequisites=["knows what the pictures show"]),
            "cp-age-grade-unknown": lambda: [t.update(age="unknown", gradeSuitability="unknown") for t in ab["tasks"]],
            "cp-age-grade-recorded": lambda: ab["tasks"][0].update(age={"min": 7, "max": 9, "evidence": "synthetic observation"},
                                                                   gradeSuitability=[{"jurisdiction": "KR", "grades": "1-2", "evidence": "synthetic review"}]),
        }
        if self.fault in changes:
            changes[self.fault]()

    def write(self):
        files = self.build()
        first = self.folder / self.art / (self.words[0] + ".png")     # faults that happen to a file after the export
        if self.is_("picture-file-missing"):
            first.unlink()
        if self.is_("picture-broken"):
            first.write_bytes(first.read_bytes()[:400])
        if self.is_("extra-asset-missing"):
            (self.folder / self.art / "extra_talk_prompt.png").unlink()
        if self.complete:
            self.finish(files)
        manifest = {"policyVersion": "1.0", "policyCommit": "a" * 40, "topic": self.topic,
                    "variety": {"previousPacks": ["synthetic earlier pack 1", "synthetic earlier pack 2"]},
                    "styleTokens": TOKENS + [KOREAN] * self.is_("korean-meaning-lines"), "levels": self.levels,
                    "extraAssets": [{"id": "X01", "asset": f"{self.art}/extra_talk_prompt.png", "purpose": "speaking-prompt",
                                     "pages": [{"page": n} for n in self.prompt_pages]}],
                    "files": [], "printSegments": self.segments,
                    "reviews": {}}
        if not (self.is_("plan-absent") or self.is_("plan-missing-when-required")):
            manifest["vocabularyPlan"] = self.plan()
        if self.is_("undeclared-picture"):
            del manifest["extraAssets"]
        if self.is_("topic-not-declared"):
            del manifest["topic"]
        for name in files:
            out_name = self.rename(name)
            for s in self.segments:
                if s["file"] == name:
                    s["file"] = out_name
            path = self.folder / out_name
            if self.is_("content-page-empty") and name == files[0]:
                self.docs[name].delete_page(1)
                self.docs[name].new_page(pno=1, width=A4[0], height=A4[1])
            for file, i in self.rotate:
                if file == name:
                    self.docs[name][i].set_rotation(90)
            for file, i in self.inline:
                if file == name:
                    xref = self.docs[name][i].get_contents()[-1]
                    self.docs[name].update_stream(xref, self.docs[name].xref_stream(xref) + b"\nq 24 0 0 24 500 100 cm BI /W 2 /H 2 /CS /G /BPC 8 /F /AHx ID 00ffff00> EI Q\n")
            if self.is_("korean-meaning-lines"):
                self.docs[name].subset_fonts()
            self.docs[name].save(path, garbage=3, deflate=True)
            declared = sum(len(s["pages"]) for s in self.segments if s["file"] == out_name)
            if self.is_("pdf-tail-cut") and name == files[0]:
                path.write_bytes(path.read_bytes()[:-300])
            if self.is_("not-a-pdf") and name == files[0]:
                path.write_bytes(b"This file was saved from the wrong program.\n" * 40)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if self.is_("file-changed-after-manifest") and name == files[0]:
                path.write_bytes(path.read_bytes() + b"\n% edited after the manifest was written\n%%EOF\n")
            manifest["files"].append({"name": out_name, "sha256": digest, "pages": declared})
        if self.is_("pdf-file-missing"):
            (self.folder / files[0]).unlink()
        if self.is_("undeclared-pdf"):
            (self.folder / (self.stem + "_Teacher_Guide.pdf")).write_bytes((self.folder / files[0]).read_bytes())
        if self.complete:
            year, _, week, *_ = self.stem.split("_")
            manifest = {"schemaVersion": 2, **manifest,
                        "pack": {"id": f"PK-{year}-01-W{week}-{self.unit}", "edition": {"id": "ED-teaching", "kind": "teaching", "version": "1"}, "dependency": "STANDALONE",
                                 "rights": {k: "unknown" for k in ("classroom", "freePublic", "commercial", "digital")}, "lifecycle": {"status": "Revised"}},
                        "spreads": [{"segment": "student-" + next(iter(self.tiers)), "left": 2, "right": 3, "purpose": "the two classwork pages lie open side by side"}]}
            if self.af:
                manifest["levelScheme"] = AF_ID
            self.break_manifest(manifest)
        return manifest


def build(folder, unit, fault=None, reviews=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    manifest = Pack(folder, unit, fault).write()
    manifest["reviews"] = reviews or {}
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest
