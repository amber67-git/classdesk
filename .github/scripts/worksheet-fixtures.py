"""Build synthetic worksheet packs for the regression test.

Nothing here comes from a real pack. The three packs borrow only the unit names (Wolf, Float or
Sink, At the Restaurant) and their level structure; the words are everyday words chosen for the
test, the pictures are generated shapes, the sentences are placeholders, and the year 2000 dates
are deliberately not real curriculum weeks. Every page says so in its footer.

`build(folder, unit, fault)` writes the PDFs, the illustration files and manifest.json. A fault
name makes one specific thing wrong, so the test can prove the checker notices it.
"""
import hashlib
import json
import math
import random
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
ORANGE, BLUE = (0.95, 0.55, 0.1), (0.1, 0.3, 0.9)
NAME_DATE = "Name: ____________    Date: ____________"
PALE = (0.85, 0.92, 1.0)
TURNED = ("vocabulary-page-saved-turned", "turned-vocabulary-picture-right", "turned-topic-moved", "turned-name-date-left")


REGISTRY = json.loads((Path(__file__).resolve().parents[2] / "curriculum/activity-registry.json").read_text(encoding="utf-8"))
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
    for role in ROLES:
        if role not in chosen:
            stand_in = next((x for x in live if free(x)), None)
            if stand_in is None:
                raise RuntimeError("the registry has fewer than six active families with an active detailed activity: the synthetic packs cannot be built")
            give(role, stand_in)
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
        self.folder, self.fault = Path(folder), fault
        self.stem, self.words = UNITS[unit]
        self.unit, self.topic = unit, TOPICS[unit]
        self.art = self.stem + "_Illustration_Pack"
        self.docs, self.segments, self.levels = {}, [], {}
        self.turned, self.rotate, self.inline = None, [], []

    def is_(self, name):
        return self.fault == name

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
        if level == "AB":
            for i, w in enumerate(words):
                x, y = 60 + (i % 2) * 250, 140 + (i // 2) * 210
                side = 120 if self.is_("vocabulary-picture-size-varies") and i == 0 else 150
                self.image(pg, fitz.Rect(x, y, x + side, y + side), w, level)
                if w in printed:
                    above = self.is_("vocabulary-word-above-picture") and i == 0
                    self.text(pg, (x + 20, y - 8 if above else y + (80 if self.is_("text-on-picture") and i == 0 else 178)), w, 14, bold=True)
        else:
            step = 62 if level == "C" else 100
            side = 54 if level == "C" else 90
            for i, w in enumerate(words):
                y = 130 + i * step
                x = 440 if (self.is_("vocabulary-picture-right") or self.is_("turned-vocabulary-picture-right")) and level == "C" and i == 0 else 50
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

    def cards(self, file, level, title):
        in_body = self.is_("topic-in-body-only") and level == "AB"      # the topic is printed, but not as a header
        left_out = (self.is_("page-purpose-left-out") or in_body) and level == "AB"
        pg = self.page(file, kind="cutout", purpose="left out" if left_out else "activity", level=level, title=title)
        for i in range(8):
            x, y = 50 + (i % 2) * 250, 140 + (i // 2) * 160
            pg.draw_rect(fitz.Rect(x, y, x + 230, y + 140), color=BLACK, width=1, dashes="[4 3] 0")
            self.text(pg, (x + 20, y + 75), f"Card {i + 1}: placeholder prompt", 12)
            if in_body and i == 6:
                self.text(pg, (x + 20, y + 105), self.topic, 12)

    # ---- the pack --------------------------------------------------------------------
    def build(self):
        ws = self.stem + "_Worksheet.pdf"
        faults = {"blank": "picture-blank", "cropped": "picture-cropped", "small": "picture-low-resolution"}
        for i, w in enumerate(self.words):
            picture(self.folder / self.art / (w + ".png"), w, next((k for k, v in faults.items() if self.is_(v)), None) if i == 0 else None)
        picture(self.folder / self.art / "extra_talk_prompt.png", "extra talk prompt")
        self.prompt_pages = []
        self.black_label = self.is_("exception-recorded") or self.is_("exception-without-reason")
        for level, count in LEVELS.items():
            words = self.words[:count]
            if self.is_("five-words") and level == "AB":
                words = words[:5]
            self.segments.append({"file": ws, "label": {"AB": "A/B", "C": "C", "DE": "D/E"}[level], "pages": []})
            groups = [words] if level != "DE" else [words[:6], words[6:]]
            if self.is_("de-split-7-5") and level == "DE":
                groups = [words[:7], words[7:]]
            self.homework_started = False
            cut = level == "AB" or (level == "C" and self.unit == "float")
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
            if self.is_("same-name-pair"):          # one activity name filed under two skills
                tasks.append(self.exercise(ws, level, words, "classwork", "Same Name One", SAME_NAME[0][0], "Do the activity in the first way."))
                tasks.append(self.exercise(ws, level, words, "classwork", "Same Name Two", SAME_NAME[1][0], "Do the activity in the second way."))
            plan = [("Remember the Words", "WRT-01"), ("Missing Letters", "SPL-01"), ("Unscramble", "SPL-02"), ("My Sentences", "WRT-02")]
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
        files = [ws]
        if self.unit == "restaurant":
            rp = self.stem + "_Roleplay.pdf"
            files.append(rp)
            self.segments.append({"file": rp, "label": "Role-play", "pages": []})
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
            self.cards(rp, None, "Order and Bill")
            self.page(rp, kind="blank")
        return files

    def write(self):
        files = self.build()
        first = self.folder / self.art / (self.words[0] + ".png")     # faults that happen to a file after the export
        if self.is_("picture-file-missing"):
            first.unlink()
        if self.is_("picture-broken"):
            first.write_bytes(first.read_bytes()[:400])
        if self.is_("extra-asset-missing"):
            (self.folder / self.art / "extra_talk_prompt.png").unlink()
        manifest = {"policyVersion": "1.0", "policyCommit": "a" * 40, "topic": self.topic,
                    "variety": {"previousPacks": ["synthetic earlier pack 1", "synthetic earlier pack 2"]},
                    "styleTokens": TOKENS + [KOREAN] * self.is_("korean-meaning-lines"), "levels": self.levels,
                    "extraAssets": [{"id": "X01", "asset": f"{self.art}/extra_talk_prompt.png", "purpose": "speaking-prompt",
                                     "pages": [{"page": n} for n in self.prompt_pages]}],
                    "files": [], "printSegments": self.segments,
                    "reviews": {}}
        if self.is_("undeclared-picture"):
            del manifest["extraAssets"]
        if self.is_("topic-not-declared"):
            del manifest["topic"]
        for name in files:
            out_name = name.replace("_JAN_", "_jan_") if self.is_("bad-file-name") else name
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
        return manifest


def build(folder, unit, fault=None, reviews=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    manifest = Pack(folder, unit, fault).write()
    manifest["reviews"] = reviews or {}
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest
