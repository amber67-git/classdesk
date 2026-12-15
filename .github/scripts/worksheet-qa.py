"""Structural checks for the worksheet manifest, the activity registry and the policy documents.

Standard library only. This file never opens a PDF or an image: that is done by
worksheet-artifact-qa.py, which reuses the rules and the manifest checks defined here.

    python3 .github/scripts/worksheet-qa.py manifest.json        check one manifest (failures, and REVIEW lines for a person)
    python3 .github/scripts/worksheet-qa.py --self-test          registry, documents and synthetic manifests
    python3 .github/scripts/worksheet-qa.py --inventory          current number of entries per collection
    python3 .github/scripts/worksheet-qa.py --check-stability OLD_REGISTRY.json
    python3 .github/scripts/worksheet-qa.py --check-policy-commit SHA [REF]    REF defaults to origin/main
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES = json.loads((ROOT / "curriculum/worksheet-rules.json").read_text(encoding="utf-8"))
REG = json.loads((ROOT / "curriculum/activity-registry.json").read_text(encoding="utf-8"))

# One ID shape per collection. A new entry takes the next free number; an ID is never reused.
# "expansion" holds what the owner added after the recovered catalog; it shares the skill-number
# sequence of "detail" (WRT-11 is recovered, WRT-12 is an addition), so no ID can exist in both.
COLLECTIONS = {"detail": r"[A-Z]{2,4}-\d{2,}", "family": r"A\d{2,}", "ideas": r"I\d{2,}", "expansion": r"[A-Z]{2,4}-\d{2,}", "bookReport": r"BR-\d{2,}"}
MAPPED = ("detail", "ideas", "expansion")       # collections whose entries must carry a family mapping
SKILLED = ("detail", "expansion")               # collections whose IDs start with a skill code
PAGE_KINDS = {"normal", "cutout", "blank", "menu-front", "menu-back"}
PAGE_PURPOSES = {"vocabulary", "classwork", "homework", "activity", "other"}


def active(k, reg=None):
    return [x for x in (REG if reg is None else reg).get(k, []) if x.get("status") != "retired"]


class Index:
    """The active part of a registry, as the task rules need it."""

    def __init__(self, reg):
        self.families = {x["id"] for x in active("family", reg)}
        # A missing field is reported by registry_errors; it must not stop this file from loading.
        self.crosswalk = {x["id"]: {x.get("primaryFamily"), *(x.get("alternativeFamilies") if isinstance(x.get("alternativeFamilies"), list) else [])}
                          for k in MAPPED for x in active(k, reg)}
        self.name = {x["id"]: x["name"].strip().casefold() for k in MAPPED for x in active(k, reg)}
        self.paragraph = {x["id"] for k in MAPPED for x in active(k, reg) if x.get("paragraph") is True}
        # A step before paragraph writing (draw, label and tell) is not paragraph writing: it does not call for the paragraph review.
        self.precursor = {x["id"] for k in MAPPED for x in active(k, reg) if x.get("paragraphPrecursor") is True}


LIVE = Index(REG)
FAMILIES, CROSSWALK = LIVE.families, LIVE.crosswalk


def task_family_valid(t, idx=LIVE):
    typ, family = t.get("type"), t.get("family")
    if typ in idx.families:
        return family == typ
    return typ in idx.crosswalk and family in idx.crosswalk[typ]


def distinct_tasks(tasks, idx=LIVE, by_name_only=False):
    """Number of different learning operations, never the number of labels.

    A broad family code adds nothing on top of a detailed activity recorded under that family,
    and two detailed activities with the same name under the same family (the same operation
    filed under two skills, such as RDG-07 and CT-07 "Cause and Effect") count once. One
    activity recorded twice counts once too, also when the two records carry different family
    tags: an alternative tag is not a second exercise.

    by_name_only answers a second question: how many there would be if every two activities of
    one name were the same activity, whatever family each was recorded under. The PDF checker uses
    it to tell a person when such a pair is what lifts a level over the minimum.
    """
    detailed, broad = operations(tasks, idx, by_name_only)
    return len(detailed) + len(broad)


def operations(tasks, idx=LIVE, by_name_only=False):
    """The learning operations among the valid tasks, as both counts need them: the families each
    detailed operation was recorded under, and the broad family codes that stand alone."""
    valid = [t for t in tasks if task_family_valid(t, idx)]
    tags = {}                                   # detailed activity → every family it was recorded under
    for t in valid:
        if t["type"] in idx.crosswalk:
            tags.setdefault(t["type"], set()).add(t["family"])
    groups = []                                 # activities of one name that share a family are one operation
    for typ, fams in sorted(tags.items()):
        same = [g for g in groups if g[0] == idx.name[typ] and (by_name_only or g[1] & fams)]
        for g in same:
            groups.remove(g)
        groups.append((idx.name[typ], fams.union(*(g[1] for g in same))))
    broad = {t["type"] for t in valid if t["type"] in idx.families}
    return [g[1] for g in groups], broad - set().union(*tags.values())


def distinct_families(tasks, idx=LIVE):
    """Number of Worksheet(HM) families a level really uses. One learning operation stands for one
    family, counted as distinct_tasks counts operations: an alternative family tag, the same
    activity filed under a second skill, or the broad code of a family a detailed activity was
    recorded under, does not add a family. So a level never has more families than exercise types."""
    detailed, broad = operations(tasks, idx)
    taken = set(broad)
    for fams in sorted(detailed, key=lambda f: (len(f), sorted(f))):      # operations with one tag choose first
        free = sorted(fams - taken)
        taken.add(free[0] if free else sorted(fams)[0])
    return len(taken)


def registry_errors(reg=None):
    """Shape rules that stay true however many entries are added."""
    reg = REG if reg is None else reg
    errors, seen = [], {}
    families = {x.get("id") for x in reg.get("family", []) if isinstance(x, dict)}
    retired = {x.get("id") for x in reg.get("family", []) if isinstance(x, dict) and x.get("status") == "retired"}
    skills = reg.get("skills", {})
    for k, shape in COLLECTIONS.items():
        entries = reg.get(k)
        if not isinstance(entries, list) or not entries:
            errors.append(k + ": collection missing or empty")
            continue
        names = set()
        for x in entries:
            i = x.get("id") if isinstance(x, dict) else None
            if not isinstance(i, str) or not re.fullmatch(shape, i):
                errors.append(f"{k}: bad ID {i!r}")
                continue
            if i in seen:
                errors.append(f"{i}: ID used in both {seen[i]} and {k}")
            seen[i] = k
            name = x.get("name")
            if not isinstance(name, str) or not name.strip():
                errors.append(i + ": name missing")
                continue
            key = (x.get("skill"), name.strip().casefold())
            if key in names:
                errors.append(f"{i}: name {name!r} repeated inside {k}")
            names.add(key)
            if x.get("status", "active") not in ("active", "retired"):
                errors.append(i + ": status must be active or retired")
            former = x.get("formerNames", [])
            if not isinstance(former, list) or not all(isinstance(n, str) and n.strip() for n in former):
                errors.append(i + ": formerNames must be a list of names")
            if k == "expansion":
                # A recommendation, not a limit: no check refuses an activity at another level.
                if not isinstance(x.get("recommendedLevels"), list) or not x["recommendedLevels"] or not set(x["recommendedLevels"]) <= set(RULES["levels"]):
                    errors.append(i + ": recommendedLevels must name the levels the activity is recommended for")
                if x.get("paragraph") is True and x.get("paragraphPrecursor") is True:
                    errors.append(i + ": an activity is paragraph writing or a step before it, not both")
                if any(d.get("skill") == x.get("skill") and str(d.get("name", "")).strip().casefold() == name.strip().casefold() for d in reg.get("detail", [])):
                    errors.append(f"{i}: name {name!r} already exists among the recovered {x.get('skill')} activities")
            if k == "bookReport" and (x.get("proposedFamily") is not None or x.get("proposedAlternatives")):
                suggested = [x.get("proposedFamily"), *x.get("proposedAlternatives", [])]
                if len(suggested) != len(set(suggested)) or not set(suggested) <= families:
                    errors.append(i + ": proposed family mapping must use existing family IDs once each")
            if k in SKILLED:
                if x.get("skill") not in skills:
                    errors.append(f"{i}: skill {x.get('skill')!r} is not listed under skills")
                if i.split("-")[0] != x.get("skill") or i.startswith("BR-"):
                    errors.append(i + ": ID prefix must be the skill code")
            if k in MAPPED or (k == "bookReport" and x.get("primaryFamily") is not None):
                alt = x.get("alternativeFamilies", [] if k == "bookReport" else None)
                codes = [x.get("primaryFamily"), *(alt if isinstance(alt, list) else [None])]
                if not isinstance(alt, list) or len(codes) != len(set(codes)) or not set(codes) <= families:
                    errors.append(i + ": family mapping must use existing family IDs once each")
                elif x.get("status") != "retired" and set(codes) & retired:
                    errors.append(i + ": an active entry is mapped to a retired family")
    return errors


def stability_errors(old, new=None):
    """Every ID that was ever published still exists and still means the same thing."""
    new = REG if new is None else new
    errors = []
    for k in COLLECTIONS:
        now = {x["id"]: x for x in new.get(k, [])}
        for x in old.get(k, []):
            cur = now.get(x["id"])
            if cur is None:
                errors.append(f"{x['id']}: removed — mark it \"status\": \"retired\" instead of deleting it")
            elif not isinstance(cur.get("formerNames", []), list):
                errors.append(f"{x['id']}: formerNames must be a list of names")
            elif cur["name"] != x["name"] and x["name"] not in cur.get("formerNames", []):
                errors.append(f"{x['id']}: renamed from {x['name']!r} without listing the old name in formerNames")
            elif not set(x.get("formerNames", [])) <= set(cur.get("formerNames", [])):
                errors.append(f"{x['id']}: an earlier name was dropped from formerNames")
            elif cur.get("skill") != x.get("skill"):
                errors.append(f"{x['id']}: moved to another skill")
    return errors


POLICY_PATHS = ("curriculum", "docs/curriculum", "AGENTS.md")       # everything that states a rule
CHECKER_PATHS = (".github/scripts/worksheet-qa.py", ".github/scripts/worksheet-artifact-qa.py")     # what applies the rules


def policy_commit_errors(sha, ref="origin/main", root=None, candidate=False):
    """A manifest names the commit whose rules it followed. That commit must be approved policy
    (part of main, not a branch or an open PR) and its rules must be the ones this check runs with:
    the rule files and the two checkers of this checkout are compared with that commit. An edited
    checker is not the checker of that commit, whatever the rule files say.

    candidate=True is for a pilot before the merge: the commit must be part of the named candidate
    branch instead. That proves which draft rules were applied; it never makes them approved policy."""
    def git(*a):
        return subprocess.run(["git", *a], cwd=root or ROOT, capture_output=True)
    if not re.fullmatch(r"[0-9a-f]{40}", str(sha)) or git("cat-file", "-e", sha + "^{commit}").returncode:
        return [f"policy commit {str(sha)[:12]} is not in this checkout: fetch {'the candidate branch' if candidate else 'main'} first, then record its full SHA"]
    errors = []
    if git("merge-base", "--is-ancestor", sha, ref).returncode:
        errors.append(f"policy commit {sha[:12]} is not part of the candidate {ref}: record the commit of the candidate branch that was checked out" if candidate
                      else f"policy commit {sha[:12]} is not part of {ref}: a branch or an open PR is not approved policy")
    changed = git("diff", "--name-only", sha, "--", *POLICY_PATHS, *CHECKER_PATHS)
    extra = git("ls-files", "--others", "--exclude-standard", "--", *POLICY_PATHS, *CHECKER_PATHS)
    if changed.returncode or extra.returncode:
        # No answer is not "no difference": a damaged checkout must not pass as matching policy.
        return errors + [f"the rule files and checkers could not be compared with policy commit {sha[:12]}: git failed in this checkout"]
    for f in changed.stdout.decode().split("\n"):
        if f:
            errors.append(f"{f} differs between policy commit {sha[:12]} and this checkout: " + (
                "the result would not be the result of that commit's checker" if f in CHECKER_PATHS else "re-validate against the current rules"))
    for f in extra.stdout.decode().split("\n"):
        if f:
            errors.append(f"{f} is in this checkout but not in policy commit {sha[:12]}")
    return errors


def resolve_ref(ref, root=None):
    """The full commit a branch name or a SHA stands for in this checkout, or None."""
    try:
        out = subprocess.run(["git", "rev-parse", "--verify", "--quiet", str(ref) + "^{commit}"], cwd=root or ROOT, capture_output=True, text=True)
    except OSError:
        return None
    return out.stdout.strip() if out.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", out.stdout.strip()) else None


def bullets(md, heading):
    """The first bullet list under a heading."""
    m = re.search(r"^#+ " + re.escape(heading) + r"\s*\n\s*((?:- .*\n?)+)", md, re.M)
    return [line[2:].strip() for line in m.group(1).splitlines()] if m else None


def template_token_errors(template):
    """The measured template is a list of text roles in the rules file. It exists exactly when the status says measured:
    proposed values are never written there, so nothing can be compared with them as if they were the template."""
    tokens = template.get("tokens")
    if template.get("status") == "measured":
        ok = isinstance(tokens, list) and tokens and all(
            isinstance(t, dict) and isinstance(t.get("role"), str) and t["role"].strip() and isinstance(t.get("font"), str) and t["font"].strip()
            and isinstance(t.get("size"), (int, float)) and not isinstance(t.get("size"), bool) and re.fullmatch(r"#[0-9A-Fa-f]{6}", str(t.get("color"))) for t in tokens)
        roles = [t["role"].strip().casefold() for t in tokens] if ok else []
        return [] if ok and len(roles) == len(set(roles)) else [
            "worksheet-rules.json: templateTokens.status is measured, so templateTokens.tokens must list each measured text role once (role, font, size, color)"]
    return [] if tokens is None else ["worksheet-rules.json: templateTokens.tokens holds values while the status is proposed; proposed values are not a measured template"]


def docs_sync_errors():
    """The documents explain the rules; the JSON files hold them. Report every place they disagree."""
    errors = []
    docs = ROOT / "docs/curriculum"
    lib = (docs / "MASTER_ACTIVITY_LIBRARY.md").read_text(encoding="utf-8")
    for code, title in REG.get("skills", {}).items():
        want = [x["name"] for x in REG["detail"] if x["skill"] == code]
        if bullets(lib, title + " Activity Library") != want:
            errors.append(f"MASTER_ACTIVITY_LIBRARY.md: the {title} list differs from the registry")
    listed = set(re.findall(r"^### (.+) Activity Library\s*$", lib, re.M))
    if listed != set(REG.get("skills", {}).values()):
        errors.append("MASTER_ACTIVITY_LIBRARY.md: skill sections differ from the registry's skills")
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lib.splitlines() if line.startswith("|")]
    if [(r[0], r[1], r[2]) for r in rows if re.fullmatch(COLLECTIONS["family"], r[0])] != [(x["id"], x["ko"], x["name"]) for x in REG["family"]]:
        errors.append("MASTER_ACTIVITY_LIBRARY.md: the family table differs from the registry")
    if [(r[0], r[1]) for r in rows if re.fullmatch(COLLECTIONS["ideas"], r[0])] != [(x["id"], x["name"]) for x in REG["ideas"]]:
        errors.append("MASTER_ACTIVITY_LIBRARY.md: the ideas table differs from the registry")
    by_id = {x["id"]: x for k in MAPPED for x in REG[k]}
    sample = lib.split("## Activity crosswalk", 1)[-1]
    for r in ([c.strip() for c in line.strip().strip("|").split("|")] for line in sample.splitlines() if line.startswith("|")):
        if r[0] in by_id and len(r) >= 4:
            x = by_id[r[0]]
            if r[1] != x["name"] or r[2] != x["primaryFamily"] or not set(re.findall(r"A\d{2,}", r[3])) <= set(x["alternativeFamilies"]):
                errors.append(f"MASTER_ACTIVITY_LIBRARY.md: the crosswalk row for {r[0]} differs from the registry")
    added = re.search(r"^## Owner-approved additions\s*\n(.*?)(?=^## )", lib, re.M | re.S)
    table = [[c.strip() for c in line.strip().strip("|").split("|")] for line in (added.group(1) if added else "").splitlines() if line.startswith("|")]
    want = [[x["id"], x["name"], ", ".join(x["recommendedLevels"]), x["primaryFamily"], ", ".join(x["alternativeFamilies"]) or "—"] for x in REG["expansion"]]
    if [r for r in table if re.fullmatch(COLLECTIONS["expansion"], r[0])] != want:
        errors.append("MASTER_ACTIVITY_LIBRARY.md: the owner-approved additions table differs from the registry")
    book = (docs / "BOOK_REPORT_ACTIVITY_LIBRARY.md").read_text(encoding="utf-8")
    if bullets(book, "Activity Examples") != [x["name"] for x in REG["bookReport"]]:
        errors.append("BOOK_REPORT_ACTIVITY_LIBRARY.md: the activity list differs from the registry")
    core = (docs / "WORKSHEET_CORE_PRINCIPLES.md").read_text(encoding="utf-8")
    m = re.search(r"^\| Core book words \| Exactly (\d+) \| Exactly (\d+) \| Exactly (\d+) \|", core, re.M)
    if not m or [int(n) for n in m.groups()] != [RULES["levels"][k]["coreWords"] for k in ("AB", "C", "DE")]:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: core word counts differ from worksheet-rules.json")
    m = re.search(r"^\| Vocabulary layout \|.*\| (\d+) pages, (\d+) words each", core, re.M)
    de = RULES["levels"]["DE"]
    if not m or [int(n) for n in m.groups()] != [de["vocabularyPages"], de["wordsPerVocabularyPage"]]:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: D/E vocabulary pages differ from worksheet-rules.json")
    m = re.search(r"^\| Homework \| At least (\d+) ", core, re.M)
    if not m or int(m.group(1)) != RULES["minHomeworkPages"]:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: homework minimum differs from worksheet-rules.json")
    number = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
    m = re.search(r"at least (\w+) distinct task types across classwork/homework per level and (\w+) distinct substantive homework page purposes", core)
    if not m or [number.get(w, w) for w in m.groups()] != [RULES["minDistinctTaskTypes"], RULES["minHomeworkPurposes"]]:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: minimum task types or homework purposes differ from worksheet-rules.json")
    m = re.search(r"at least (\w+) different Worksheet\(HM\) family codes per level", core)
    t = re.search(r"target at least (\w+) distinct A-codes per level", core)
    if not m or not t or [number.get(m.group(1)), number.get(t.group(1))] != [RULES["recommendedDistinctFamilies"], RULES["targetDistinctFamilies"]]:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: recommended or target number of families differs from worksheet-rules.json")
    errors += template_token_errors(RULES["templateTokens"])
    # The token table is either proposed or measured, and the design document says which, in the words the rules file uses.
    design = (docs / "WORKSHEET_DESIGN_SYSTEM.md").read_text(encoding="utf-8")
    stated = re.search(r"\*\*Status of the values: (PROPOSED|MEASURED)\b", design)
    if not stated or stated.group(1).lower() != RULES["templateTokens"]["status"]:
        errors.append("WORKSHEET_DESIGN_SYSTEM.md: status of the style tokens differs from templateTokens.status in worksheet-rules.json")
    for name, text in (("WORKSHEET_CORE_PRINCIPLES.md", core),
                       ("WORKSHEET_DESIGN_SYSTEM.md", (docs / "WORKSHEET_DESIGN_SYSTEM.md").read_text(encoding="utf-8"))):
        if {c.upper() for c in re.findall(r"reference (#[0-9A-Fa-f]{6})", text)} - {RULES["homeworkColor"].upper()}:
            errors.append(name + ": homework red differs from worksheet-rules.json")
    for example in re.findall(r"`(\d{4}_[A-Za-z0-9_]+\.pdf)`", core):
        if not re.fullmatch(RULES["filenamePattern"], example):
            errors.append(f"WORKSHEET_CORE_PRINCIPLES.md: example file name {example} does not match filenamePattern")
    check = (docs / "WORKSHEET_QA_CHECKLIST.md").read_text(encoding="utf-8")
    gate = check.split("## What a file measurement", 1)[0]
    if re.findall(r"^\| ([A-Z]+-\d+) \|", gate, re.M) != RULES["requiredReviewIds"]:
        errors.append("WORKSHEET_QA_CHECKLIST.md: check IDs differ from requiredReviewIds")
    # Every result code the artifact checker can print is explained in the checklist, and nothing else is.
    emitted = {c for f in ("worksheet-artifact-qa.py", "worksheet-qa.py")
               for c in re.findall(r'"([A-Z]+-\d+/[a-z0-9-]+)"', (ROOT / ".github/scripts" / f).read_text(encoding="utf-8"))}
    explained = set(re.findall(r"`([A-Z]+-\d+/[a-z0-9-]+)`", check))
    if emitted != explained:
        errors.append("WORKSHEET_QA_CHECKLIST.md: result codes differ from the two checkers: " + ", ".join(sorted(emitted ^ explained)))
    # A rule is written once. The same long line in two documents is a second copy waiting to drift.
    seen = {}
    for path in sorted(docs.glob("*.md")):
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if len(line) >= 80 and not line.startswith("|") and seen.setdefault(line, path.name) != path.name:
                errors.append(f"{path.name}: repeats a line of {seen[line]}: “{line[:60]}…”")
    return errors


def private_material_errors():
    """Real packs, scans and workbooks stay out of the public repository."""
    try:
        tracked = subprocess.run(["git", "ls-files", "curriculum", "docs/curriculum"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    except (OSError, subprocess.CalledProcessError):
        tracked = [str(p.relative_to(ROOT)) for d in ("curriculum", "docs/curriculum") for p in (ROOT / d).rglob("*") if p.is_file()]
    return [f + ": only text files belong here; keep packs, scans and workbooks private"
            for f in tracked if f and not re.search(r"\.(md|json)$", f)]


def page_layout(m):
    """Physical pages of each file, in order: the print segments of a file follow one another."""
    layout = {}
    for n, s in enumerate(m.get("printSegments", [])):
        for i, p in enumerate(s.get("pages", [])):
            layout.setdefault(s.get("file"), []).append({**p, "segment": n, "indexInSegment": i})
    return layout


def page_levels(page):
    """The levels a page is for: `levels` for a page shared by several, else its single `level`."""
    if isinstance(page.get("levels"), list):
        return [x for x in page["levels"] if isinstance(x, str)]
    return [page["level"]] if isinstance(page.get("level"), str) else []


def worksheet_file(m):
    names = [f.get("name", "") for f in m.get("files", []) if str(f.get("name", "")).endswith("_Worksheet.pdf")]
    return names[0] if len(names) == 1 else None


def validate(m):
    errors = []
    def check(ok, msg):
        if not ok:
            errors.append(msg)
    if not isinstance(m, dict):
        return ["manifest must be a JSON object"]
    check(m.get("policyVersion") == RULES["version"], "policy version")
    check(bool(re.fullmatch(r"[0-9a-f]{40}", str(m.get("policyCommit", "")))), "policy commit SHA")
    check(set(m.get("levels", {})) == set(RULES["levels"]), "level keys")
    layout = page_layout(m)
    main = worksheet_file(m)
    check(main is not None, "exactly one file must end in _Worksheet.pdf")

    def content(file, n):
        # Blank backs and cut-out sheets are never homework or exercise pages.
        pages = layout.get(file)
        return pages is not None and isinstance(n, int) and not isinstance(n, bool) and 0 < n <= len(pages) and pages[n - 1].get("kind") == "normal"

    def of_level(file, n, level):
        # A task or homework page must say whose it is: a page marked for another level, or for none,
        # cannot be counted here. A page for several levels lists them in `levels`.
        if not content(file, n):
            return True                         # reported as not a content page
        return level in page_levels(layout[file][n - 1])
    for pages in layout.values():
        for page in pages:
            check(page.get("level") is None or page["level"] in RULES["levels"], "unknown page level")
            check(page.get("levels") is None or (isinstance(page["levels"], list) and bool(page["levels"]) and all(isinstance(x, str) for x in page["levels"])
                                                 and set(page["levels"]) <= set(RULES["levels"])), "unknown page level")
            check(page.get("level") is None or page.get("levels") is None, "a page names its level with level or with levels, not both")
    check(isinstance(m.get("topic"), str) and m["topic"].strip() != "", "weekly topic missing")
    variety = m.get("variety") if isinstance(m.get("variety"), dict) else {}
    earlier = variety.get("previousPacks")
    check(isinstance(earlier, list) and all(isinstance(p, str) and p.strip() for p in earlier)
          and (len({" ".join(p.split()).casefold() for p in earlier}) >= RULES["minPreviousPacksReviewed"] or (isinstance(variety.get("note"), str) and variety["note"].strip() != "")),
          "variety review: name the earlier packs that were compared, or say why fewer exist")
    exceptions = variety.get("exceptions", [])
    check(isinstance(exceptions, list) and all(isinstance(e, dict) and e.get("level") in RULES["levels"] and e.get("rule") in RULES["varietyExceptionRules"]
                                               and isinstance(e.get("reason"), str) and e["reason"].strip() != "" for e in exceptions)
          and len({(e.get("level"), e.get("rule")) for e in exceptions if isinstance(e, dict)}) == len(exceptions),
          "variety exception: each names a level, a rule that allows one, and the teaching reason, once")
    tokens = m.get("styleTokens", [])
    check(isinstance(tokens, list) and all(isinstance(t, dict) and isinstance(t.get("role"), str) and t["role"].strip() for t in tokens)
          and len({t["role"].strip().casefold() for t in tokens if isinstance(t, dict) and isinstance(t.get("role"), str)}) == len(tokens),
          "style tokens: one entry per role")
    paragraph_assigned = False
    for level, rule in RULES["levels"].items():
        d = m.get("levels", {}).get(level, {})
        words = d.get("coreWords", [])
        names = [w.get("word", "").strip().casefold() for w in words]
        check(len(names) == rule["coreWords"] and len(set(names)) == len(names) and all(names), level + ": core words")
        check(all(isinstance(w.get("asset"), str) and w["asset"].strip() for w in words), level + ": illustration declarations")
        vp = d.get("vocabularyPages", [])
        check(len(vp) == rule["vocabularyPages"], level + ": vocabulary page count")
        check(sorted(str(x).strip().casefold() for p in vp for x in p) == sorted(names), level + ": vocabulary page mapping")
        if "wordsPerVocabularyPage" in rule:
            check(all(len(p) == rule["wordsPerVocabularyPage"] for p in vp), level + ": words per page")
        hw = d.get("homework", [])
        check(len({p.get("page") for p in hw if isinstance(p.get("page"), int) and p["page"] > 0}) >= RULES["minHomeworkPages"], level + ": homework pages")
        check(len({p.get("purpose", "").strip().casefold() for p in hw if p.get("purpose", "").strip()}) >= RULES["minHomeworkPurposes"], level + ": homework purposes")
        tasks = d.get("tasks", [])
        check(all(task_family_valid(t) and t.get("purpose", "").strip() and isinstance(t.get("page"), int) and t["page"] > 0 for t in tasks), level + ": task declarations")
        check(distinct_tasks(tasks) >= RULES["minDistinctTaskTypes"], level + ": task diversity")
        # The number of families is a recommendation with a target, not a minimum: family_flags() hands it to a person.
        paragraph_assigned = paragraph_assigned or any(t.get("type") in LIVE.paragraph for t in tasks)
        listed = [p.get("page") for p in hw]
        check(len(listed) == len(set(listed)), level + ": homework page listed twice")
        check(all(content(main, n) for n in listed), level + ": homework page is not a content page of the worksheet file")
        check(all(content(t.get("file", main), t.get("page")) for t in tasks), level + ": task page is not a content page of its file")
        check(all(of_level(main, n, level) for n in listed), level + ": homework page is not marked for this level")
        check(all(of_level(t.get("file", main), t.get("page"), level) for t in tasks), level + ": task page is not marked for this level")
    files = m.get("files", [])
    check(bool(files), "no files")
    filemap = {f.get("name"): f.get("pages") for f in files}
    check(len(filemap) == len(files), "duplicate files")
    for f in files:
        check(bool(re.fullmatch(RULES["filenamePattern"], str(f.get("name", "")))), "filename")
        check(bool(re.fullmatch(r"[0-9a-f]{64}", str(f.get("sha256", "")))), "file hash declaration")
        check(isinstance(f.get("pages"), int) and f["pages"] > 0, "file page count")
    segments = m.get("printSegments", [])
    check(bool(segments), "print segments missing")
    counts = {}
    for s in segments:
        name = s.get("file")
        pages = s.get("pages", [])
        check(name in filemap and bool(pages), "invalid print segment")
        counts[name] = counts.get(name, 0) + len(pages)
        kinds = [p.get("kind") for p in pages]
        for i, kind in enumerate(kinds):
            check(kind in PAGE_KINDS, "unknown page kind")
            check(pages[i].get("purpose", "other") in PAGE_PURPOSES, "unknown page purpose")
            check(pages[i].get("mode", "standard") in RULES["designModes"], "unknown design mode")
            # An exception to a measured check is a decision: it must say which check and why.
            allow = pages[i].get("allow", [])
            reason = pages[i].get("allowReason")
            check(isinstance(allow, list) and all(isinstance(c, str) for c in allow)
                  and (not allow or (isinstance(reason, str) and reason.strip() != "")), "page exception without allowReason")
            if kind == "cutout":
                check(i % 2 == 0 and i+1 < len(kinds) and kinds[i+1] == "blank", "cutout requires recto and blank back")
            if kind == "menu-front":
                check(i % 2 == 0 and i+1 < len(kinds) and kinds[i+1] == "menu-back", "menu pairing")
            if kind == "menu-back":
                check(i > 0 and kinds[i-1] == "menu-front", "orphan menu back")
    check(counts == filemap, "segment page totals")
    extra = m.get("extraAssets", [])
    check(isinstance(extra, list), "extraAssets must be a list")
    seen = []
    for a in extra if isinstance(extra, list) else []:
        def placed(p):
            pages = layout.get(p.get("file", main)) if isinstance(p, dict) else None
            n = p.get("page") if isinstance(p, dict) else None
            return pages is not None and isinstance(n, int) and not isinstance(n, bool) and 0 < n <= len(pages) and pages[n - 1].get("kind") != "blank"
        check(isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"].strip() != "" and isinstance(a.get("asset"), str) and a["asset"].strip() != ""
              and a.get("purpose") in RULES["assetPurposes"] and isinstance(a.get("pages"), list) and bool(a["pages"]) and all(placed(p) for p in a["pages"]),
              "extra asset declaration")
        seen.append(a.get("id") if isinstance(a, dict) else None)
    check(len(seen) == len(set(seen)), "extra asset ID repeated")
    for rid in RULES["requiredReviewIds"]:
        r = m.get("reviews", {}).get(rid, {})
        check(r.get("status") == "PASS" or (rid in RULES["conditionalReviewIds"] and r.get("status") == "NA"), rid + ": status")
        if rid == "PARA-01" and paragraph_assigned:
            check(r.get("status") == "PASS", "PARA-01: a paragraph-writing task is assigned, so its review cannot be NA")
        check(isinstance(r.get("evidence"), str) and bool(r["evidence"].strip()), rid + ": evidence missing")
    return errors


def family_flags(m):
    """Lines for a person about the number of Worksheet(HM) families per level: (code, level, message).

    Four families are recommended and six are the target; neither is a minimum. Fewer than four is
    acceptable only for a teaching reason recorded in the manifest (variety.exceptions), and a person
    confirms that reason. The minimum of distinct exercise types and of homework purposes is a
    different rule and stays a failure in validate().
    """
    flags = []
    variety = m.get("variety") if isinstance(m.get("variety"), dict) else {}
    recorded = variety.get("exceptions") if isinstance(variety.get("exceptions"), list) else []
    reasons = {e.get("level"): e.get("reason") for e in recorded if isinstance(e, dict) and e.get("rule") == "families"}
    recommended, target = RULES["recommendedDistinctFamilies"], RULES["targetDistinctFamilies"]
    for level in RULES["levels"]:
        d = m.get("levels", {}).get(level, {}) if isinstance(m.get("levels"), dict) else {}
        used = distinct_families([t for t in d.get("tasks", []) if isinstance(t, dict)])
        reason = reasons.get(level)
        if used < recommended:
            why = f"exception in the manifest: {reason}" if isinstance(reason, str) and reason.strip() else "no teaching reason is recorded in variety.exceptions: record it before approval"
            flags.append(("VAR-01/below-family-recommendation", level, f"{used} Worksheet(HM) families are used; at least {recommended} are recommended — {why}"))
        elif used < target:
            flags.append(("VAR-01/below-family-target", level, f"{used} Worksheet(HM) families are used; the flexible target is {target}"))
    return flags


def self_test():
    import copy
    # One after the other: a registry fault is reported before the document comparison reads the registry on trust.
    for find in (registry_errors, docs_sync_errors, private_material_errors):
        problems = find()
        assert not problems, "\n".join(problems)
    assert set(RULES["conditionalReviewIds"]) <= set(RULES["requiredReviewIds"])

    # The registry checks must not depend on how many entries exist: grow a copy and re-check it.
    grown = copy.deepcopy(REG)
    nxt = {k: max(int(re.search(r"\d+$", x["id"]).group()) for x in REG[k]) + 1 for k in ("family", "ideas", "bookReport")}
    skill = REG["detail"][0]["skill"]
    family = active("family")[0]["id"]          # not a fixed ID: any family may be retired one day
    grown["family"].append({"id": f"A{nxt['family']:02d}", "name": "Synthetic family", "ko": "가상"})
    grown["ideas"].append({"id": f"I{nxt['ideas']:02d}", "name": "Synthetic idea", "primaryFamily": family, "alternativeFamilies": []})
    grown["bookReport"].append({"id": f"BR-{nxt['bookReport']:02d}", "name": "Synthetic report", "primaryFamily": None})
    free = 1 + max(int(x["id"].split("-")[1]) for k in SKILLED for x in REG[k] if x["skill"] == skill)
    grown["detail"].append({"id": f"{skill}-{free:02d}", "skill": skill, "name": "Synthetic activity", "primaryFamily": family, "alternativeFamilies": []})
    grown["expansion"].append({"id": f"{skill}-{free + 1:02d}", "skill": skill, "name": "Synthetic addition", "recommendedLevels": ["C"],
                               "primaryFamily": family, "alternativeFamilies": [], "paragraph": True})
    assert not registry_errors(grown), registry_errors(grown)
    assert not stability_errors(REG, grown), "adding entries must not look like a change to existing IDs"
    # Nothing here leans on what a live entry is called: the new name is one no entry has or ever had, and
    # the rules about names and their history are tested further down on a registry of their own.
    taken = {str(n).strip().casefold() for k in COLLECTIONS for x in grown.get(k, []) for n in (x.get("name"), *x.get("formerNames", []))}
    renamed = next(n for n in (f"Synthetic new name {i}" for i in range(len(taken) + 1)) if n.casefold() not in taken)
    moved = next(x["skill"] for k in SKILLED for x in grown[k] + [{"skill": "synthetic-other-skill"}] if x["skill"] != REG["detail"][0]["skill"])
    for breakage in (lambda r: r["detail"].pop(0),                                   # an ID disappears
                     lambda r: r["detail"][0].update(skill=moved)):                  # an ID changes meaning
        c = copy.deepcopy(grown)
        breakage(c)
        assert stability_errors(REG, c), "a changed ID was not noticed"
    c = copy.deepcopy(grown)
    c["detail"][0].update(name=renamed, formerNames=[*REG["detail"][0].get("formerNames", []), REG["detail"][0]["name"]])
    c["detail"][1]["status"] = "retired"
    assert not stability_errors(REG, c) and not registry_errors(c)
    for breakage in (lambda r: r["ideas"].append(dict(r["ideas"][0])),               # same ID twice
                     lambda r: r["ideas"][0].update(id=r["family"][0]["id"]),        # ID of another collection
                     lambda r: r["detail"][0].update(primaryFamily="A999"),          # unknown family
                     lambda r: r["detail"][0].update(alternativeFamilies=[r["detail"][0]["primaryFamily"]]),
                     lambda r: r["detail"][0].update(id="XX-01"),                    # prefix is not the skill
                     lambda r: r["bookReport"][0].update(id="VOC-99"),
                     lambda r: r["bookReport"][0].update(proposedFamily="A999"),
                     lambda r: r["expansion"][0].update(id=r["detail"][0]["id"]),           # an addition may not take a recovered ID
                     lambda r: r["expansion"][0].update(name=next(d["name"] for d in r["detail"] if d["skill"] == r["expansion"][0]["skill"])),
                     lambda r: r["expansion"][0].update(recommendedLevels=["Z"]),
                     lambda r: r["expansion"][0].update(paragraph=True, paragraphPrecursor=True),
                     lambda r: r["family"][0].update(name=" ")):
        c = copy.deepcopy(grown)
        breakage(c)
        assert registry_errors(c), "a broken registry was accepted"

    # Counting rules, on a small registry of their own: retiring a real ID must not break a test.
    toy = Index({"family": [{"id": "A01", "name": "one"}, {"id": "A02", "name": "two"}, {"id": "A03", "name": "three", "status": "retired"}],
                 "detail": [{"id": "VOC-01", "skill": "VOC", "name": "Same", "primaryFamily": "A01", "alternativeFamilies": ["A02"]},
                            {"id": "CT-01", "skill": "CT", "name": "Same", "primaryFamily": "A01", "alternativeFamilies": []},
                            {"id": "VOC-02", "skill": "VOC", "name": "Other", "primaryFamily": "A01", "alternativeFamilies": []},
                            {"id": "VOC-03", "skill": "VOC", "name": "Gone", "primaryFamily": "A01", "alternativeFamilies": [], "status": "retired"}],
                 "ideas": []})
    def t(typ, fam):
        return {"type": typ, "family": fam}
    assert distinct_tasks([t("VOC-01", "A01"), t("A01", "A01")], toy) == 1          # broad label on top of its member
    assert distinct_tasks([t("VOC-01", "A01"), t("VOC-02", "A01")], toy) == 2       # two operations, one family
    assert distinct_tasks([t("VOC-01", "A01"), t("CT-01", "A01")], toy) == 1        # same operation under two skills
    assert distinct_tasks([t("VOC-01", "A02"), t("CT-01", "A01")], toy) == 2        # same name, different format
    assert distinct_tasks([t("VOC-01", "A02"), t("CT-01", "A01")], toy, by_name_only=True) == 1      # … if a person finds they are one activity
    assert distinct_tasks([t("VOC-01", "A02"), t("CT-01", "A01"), t("VOC-02", "A01")], toy, by_name_only=True) == 2
    assert distinct_tasks([t("VOC-01", "A01"), t("VOC-01", "A01")], toy) == 1
    assert distinct_tasks([t("VOC-01", "A01"), t("VOC-01", "A02")], toy) == 1       # one activity under two family tags
    assert distinct_tasks([t("VOC-01", "A01"), t("VOC-01", "A02"), t("VOC-02", "A01")], toy) == 2
    assert distinct_families([t("VOC-01", "A01"), t("VOC-01", "A02")], toy) == 1    # an alternative tag is not a second family
    assert distinct_families([t("VOC-01", "A01"), t("VOC-01", "A02"), t("VOC-02", "A01")], toy) == 2
    assert distinct_families([t("VOC-01", "A02"), t("CT-01", "A01"), t("A02", "A02")], toy) == 2
    # Families are counted per learning operation, as exercise types are: what is one exercise is one family.
    assert distinct_families([t("VOC-01", "A01"), t("VOC-01", "A02"), t("CT-01", "A01")], toy) == 1     # one operation under two skills, one of them tagged twice
    assert distinct_families([t("A01", "A01"), t("VOC-01", "A01"), t("VOC-01", "A02")], toy) == 1      # the broad code of a family its member was recorded under
    assert distinct_families([t("A02", "A02"), t("VOC-02", "A01")], toy) == 2                          # a broad code that stands alone is a family
    for some in ([t("VOC-01", "A01"), t("VOC-01", "A02"), t("CT-01", "A01"), t("VOC-02", "A01"), t("A02", "A02")], [t("A01", "A01"), t("A02", "A02")], []):
        assert distinct_families(some, toy) <= distinct_tasks(some, toy), "more families than exercises"
    assert Index({"family": [{"id": "A01", "name": "one"}], "detail": [{"id": "VOC-01", "skill": "VOC", "name": "No list"}], "ideas": []}).crosswalk == {"VOC-01": {None}}
    assert distinct_tasks([t("VOC-01", "A01"), t("A02", "A02")], toy) == 2
    assert task_family_valid(t("VOC-01", "A02"), toy) and not task_family_valid(t("VOC-01", "A03"), toy)
    assert not task_family_valid(t("VOC-03", "A01"), toy) and not task_family_valid(t("A03", "A03"), toy), "retired IDs are not accepted"
    fams = sorted(FAMILIES)[:RULES["minDistinctTaskTypes"]]
    assert len(fams) == RULES["minDistinctTaskTypes"], "the registry needs at least as many active families as the minimum task types"
    detail = sorted(CROSSWALK)[0]
    wrong = next(f for f in sorted(FAMILIES) if f not in CROSSWALK[detail])
    assert not task_family_valid(t(REG["bookReport"][0]["id"], fams[0])), "Book Report IDs have no approved family mapping yet"
    assert not re.fullmatch(RULES["filenamePattern"], "\uff12\uff10\uff12\uff16_DEC_03_Test_Worksheet.pdf"), "file names are ASCII"

    name = "2026_DEC_03_Test_Worksheet.pdf"
    shared = list(RULES["levels"])              # this small pack's content pages serve every level
    pages = [{"kind":"cutout"},{"kind":"blank"}] + [{"kind":"normal","levels":shared} for _ in range(4)]
    m = {"policyVersion": RULES["version"], "policyCommit": "a"*40, "levels": {}, "topic": "Test",
         "variety": {"previousPacks": ["2026_NOV_04_One", "2026_DEC_01_Two"]},
         "files": [{"name":name,"sha256":"b"*64,"pages":len(pages)}],
         "printSegments":[{"file":name,"pages":pages}],
         "reviews":{x:{"status":"PASS","evidence":"synthetic fixture only"} for x in RULES["requiredReviewIds"]}}
    for k,r in RULES["levels"].items():
        words = ["word"+str(i) for i in range(r["coreWords"])]
        per = r.get("wordsPerVocabularyPage", len(words))
        m["levels"][k]={"coreWords":[{"word":w,"asset":"synthetic-"+w} for w in words],
            "vocabularyPages":[words[i:i+per] for i in range(0, len(words), per)],
            "homework":[{"page":i+3,"purpose":str(i)} for i in range(4)],
            "tasks":[{"page":i+3,"type":f,"family":f,"purpose":str(i)} for i, f in enumerate(fams)]}
    assert not validate(m), validate(m)
    for change in (lambda x:x["levels"]["AB"]["coreWords"].pop(),
                   lambda x:x["levels"]["C"]["homework"].pop(),
                   lambda x:x["levels"]["DE"]["coreWords"][0].update(asset=""),
                   lambda x:x["levels"]["DE"].update(vocabularyPages=[x["levels"]["DE"]["vocabularyPages"][0] + x["levels"]["DE"]["vocabularyPages"][1][:1], x["levels"]["DE"]["vocabularyPages"][1][1:]]),
                   lambda x:x["printSegments"][0]["pages"][1].update(kind="normal"),
                   lambda x:x["printSegments"][0]["pages"].insert(0, {"kind":"normal"}) or x["files"][0].update(pages=7),
                   lambda x:x["levels"]["AB"]["homework"][0].update(page=2),      # a blank back counted as homework
                   lambda x:x["levels"]["AB"]["homework"][0].update(page=1),      # a cut-out sheet counted as homework
                   lambda x:x["levels"]["AB"]["homework"][0].update(page=99),
                   lambda x:x["levels"]["C"]["tasks"][0].update(page=2),
                   lambda x:x["files"][0].update(pages=5),
                   lambda x:x["files"][0].update(name="2026_dec_03_Test_Worksheet.pdf"),
                   lambda x:x["reviews"]["IMG-01"].update(status="NOT CHECKED"),
                   lambda x:x["reviews"]["SRC-01"].update(evidence=""),
                   lambda x:x["levels"]["C"]["tasks"][0].update(type="unknown"),
                   lambda x:x["levels"]["C"]["tasks"][0].update(family=fams[1]),
                   lambda x:x["levels"]["C"]["tasks"][0].update(type=detail,family=wrong),
                   lambda x:x["levels"]["C"]["tasks"][0].update(type=fams[1],family=fams[1]),     # only three kinds left
                   lambda x:x["levels"]["C"]["tasks"][0].update(file=name,page=2),               # naming the file does not skip the page rule
                   lambda x:x["levels"]["C"]["tasks"][0].update(file="2026_DEC_03_Test_Roleplay.pdf"),
                   lambda x:x["levels"]["C"]["homework"].append({"page":3,"purpose":"extra"}),    # a second purpose on one page
                   lambda x:x["levels"]["C"]["homework"].__setitem__(3, {"page":3,"purpose":"3"}),
                   lambda x:x["files"][0].update(name=name.replace("Worksheet","Roleplay")) or x["printSegments"][0].update(file=name.replace("Worksheet","Roleplay")),
                   lambda x:x["printSegments"][0]["pages"][2].update(allow=["HW-02/homework-label-color"],allowReason=None),
                   lambda x:x["printSegments"][0]["pages"][2].update(allow=["HW-02/homework-label-color"],allowReason="  ")):
        c=copy.deepcopy(m)
        change(c)
        assert validate(c), "negative fixture unexpectedly passed"
    # The rules below must be the ones that object, not some other rule that happens to fail too.
    other = name.replace("Test", "Other")
    for change, message in (
            (lambda x:x["files"][0].update(name=name.replace("Worksheet","Roleplay")) or x["printSegments"][0].update(file=name.replace("Worksheet","Roleplay")),
             "exactly one file must end in _Worksheet.pdf"),
            (lambda x:x["files"].append({"name":other,"sha256":"c"*64,"pages":1}) or x["printSegments"].append({"file":other,"pages":[{"kind":"normal"}]}),
             "exactly one file must end in _Worksheet.pdf"),
            (lambda x:x["printSegments"][0]["pages"][2].update(allow=["HW-02/homework-label-color"],allowReason=None), "page exception without allowReason"),
            (lambda x:x["printSegments"][0]["pages"][2].update(allow=["HW-02/homework-label-color"],allowReason=7), "page exception without allowReason"),
            (lambda x:x["printSegments"][0]["pages"][2].update(allow=["HW-02/homework-label-color"],allowReason="  "), "page exception without allowReason"),
            (lambda x:x["printSegments"][0]["pages"][2].update(allow="HW-02/homework-label-color",allowReason="owner accepted"), "page exception without allowReason"),
            (lambda x:x["levels"]["C"]["homework"].append({"page":3,"purpose":"extra"}), "C: homework page listed twice"),
            (lambda x:x["levels"]["C"]["tasks"][0].update(file=name,page=2), "C: task page is not a content page of its file"),
            (lambda x:x["levels"]["C"]["tasks"][0].update(file="2026_DEC_03_Test_Roleplay.pdf"), "C: task page is not a content page of its file"),
            (lambda x:x["levels"]["AB"]["homework"][0].update(page=2), "AB: homework page is not a content page of the worksheet file"),
            (lambda x:x.pop("topic"), "weekly topic missing"),
            (lambda x:x.update(topic="  "), "weekly topic missing"),
            (lambda x:x.pop("variety"), "variety review: name the earlier packs that were compared, or say why fewer exist"),
            (lambda x:x["variety"].update(previousPacks=["2026_DEC_01_Two"]), "variety review: name the earlier packs that were compared, or say why fewer exist"),
            (lambda x:x["variety"].update(previousPacks=["2026_DEC_01_Two", " 2026_dec_01_two "]), "variety review: name the earlier packs that were compared, or say why fewer exist"),
            (lambda x:x["printSegments"][0]["pages"].__setitem__(2, {"kind":"normal","level":"C"}), "AB: task page is not marked for this level"),
            (lambda x:x["printSegments"][0]["pages"].__setitem__(2, {"kind":"normal"}), "AB: task page is not marked for this level"),
            (lambda x:x["printSegments"][0]["pages"].__setitem__(2, {"kind":"normal"}), "DE: homework page is not marked for this level"),
            (lambda x:x["printSegments"][0]["pages"].__setitem__(2, {"kind":"normal","level":"C","levels":["AB","C","DE"]}), "a page names its level with level or with levels, not both"),
            (lambda x:x["printSegments"][0]["pages"].__setitem__(2, {"kind":"normal","level":"C"}), "DE: homework page is not marked for this level"),
            (lambda x:x["printSegments"][0]["pages"].__setitem__(2, {"kind":"normal","level":"Z"}), "unknown page level"),
            (lambda x:x["printSegments"][0]["pages"].__setitem__(2, {"kind":"normal","levels":[]}), "unknown page level"),
            (lambda x:x["printSegments"][0]["pages"][2].update(mode="rainbow"), "unknown design mode"),
            (lambda x:x.update(styleTokens=[{"role":"body","font":"F","size":14,"color":"#000000"},{"role":"Body","font":"F","size":12,"color":"#000000"}]), "style tokens: one entry per role"),
            (lambda x:x.update(extraAssets=[{"id":"prop-1","asset":"art/prop.png","purpose":"roleplay-prop","pages":[{"page":2}]}]), "extra asset declaration"),   # a blank back
            (lambda x:x.update(extraAssets=[{"id":"prop-1","asset":"art/prop.png","purpose":"decoration","pages":[{"page":3}]}]), "extra asset declaration"),
            (lambda x:x.update(extraAssets=[{"id":"prop-1","asset":"art/prop.png","purpose":"roleplay-prop","pages":[{"page":3}]}]*2), "extra asset ID repeated"),
            (lambda x:[t.update(type=fams[0],family=fams[0]) for t in x["levels"]["C"]["tasks"][1:]], "C: task diversity"),
            (lambda x:x["variety"].update(exceptions=[{"level":"C","rule":"families"}]), "variety exception: each names a level, a rule that allows one, and the teaching reason, once"),
            (lambda x:x["variety"].update(exceptions=[{"level":"C","rule":"families","reason":"  "}]), "variety exception: each names a level, a rule that allows one, and the teaching reason, once"),
            (lambda x:x["variety"].update(exceptions=[{"level":"C","rule":"task-types","reason":"the minimum of exercise types has no exception"}]), "variety exception: each names a level, a rule that allows one, and the teaching reason, once"),
            (lambda x:x["variety"].update(exceptions=[{"level":"Z","rule":"families","reason":"r"}]), "variety exception: each names a level, a rule that allows one, and the teaching reason, once"),
            (lambda x:x["variety"].update(exceptions=[{"level":"C","rule":"families","reason":"a"}]*2), "variety exception: each names a level, a rule that allows one, and the teaching reason, once"),
            (lambda x:x["variety"].update(exceptions="one family week"), "variety exception: each names a level, a rule that allows one, and the teaching reason, once"),
            *([(lambda x:x["levels"]["DE"]["tasks"].append({"page":3,"type":sorted(LIVE.paragraph)[0],"family":next(iter(sorted(CROSSWALK[sorted(LIVE.paragraph)[0]]))),"purpose":"p"}) or x["reviews"]["PARA-01"].update(status="NA"),
             "PARA-01: a paragraph-writing task is assigned, so its review cannot be NA")] if LIVE.paragraph else [])):
        c = copy.deepcopy(m)
        change(c)
        assert message in validate(c), (message, validate(c))
    assert validate([]) and validate({})
    c = copy.deepcopy(m)
    c["printSegments"][0]["pages"][2] = {"kind":"normal","levels":shared,"allow":["HW-02/homework-label-color"],"allowReason":"owner accepted"}
    assert not validate(c), validate(c)
    c = copy.deepcopy(m)                        # all of these are accepted
    c["variety"] = {"previousPacks": [], "note": "first pack of the course: nothing earlier to compare"}
    c["reviews"]["PARA-01"]["status"] = "NA"
    c["printSegments"][0]["pages"][2] = {"kind":"normal","mode":"activity","levels":["AB","C","DE"]}       # one page shared by the levels
    c["extraAssets"] = [{"id":"prop-1","asset":"art/prop.png","purpose":"roleplay-prop","pages":[{"page":3}]}]
    assert not validate(c), validate(c)
    # The level an added activity is recommended for is advice, not a limit: used at any other level it is accepted.
    # A step before paragraph writing is not paragraph writing, so it does not make the paragraph review mandatory.
    for entry in active("expansion"):
        for level in RULES["levels"]:
            c = copy.deepcopy(m)
            c["levels"][level]["tasks"].append({"page": 3, "type": entry["id"], "family": entry["primaryFamily"], "purpose": "added activity"})
            c["reviews"]["PARA-01"]["status"] = "PASS" if entry.get("paragraph") is True else "NA"
            assert not validate(c), (entry["id"], level, validate(c))
            if entry.get("paragraph") is True:
                c["reviews"]["PARA-01"]["status"] = "NA"
                assert "PARA-01: a paragraph-writing task is assigned, so its review cannot be NA" in validate(c), entry["id"]
    assert not LIVE.paragraph & LIVE.precursor
    stage = Index({"family": [{"id": "A01", "name": "one"}], "ideas": [], "detail": [],
                   "expansion": [{"id": "WRT-01", "skill": "WRT", "name": "Before", "primaryFamily": "A01", "alternativeFamilies": [], "paragraphPrecursor": True},
                                 {"id": "WRT-02", "skill": "WRT", "name": "Paragraph", "primaryFamily": "A01", "alternativeFamilies": [], "paragraph": True}]})
    assert stage.precursor == {"WRT-01"} and stage.paragraph == {"WRT-02"}
    # Families: four are recommended and six are the target. Neither is a failure; both are handed to a person,
    # and fewer than four needs the teaching reason recorded in the manifest.
    def flagged(x):
        return {(code, level): message for code, level, message in family_flags(x)}
    low, short = "VAR-01/below-family-recommendation", "VAR-01/below-family-target"
    assert RULES["recommendedDistinctFamilies"] <= RULES["minDistinctTaskTypes"] <= RULES["targetDistinctFamilies"], "the base manifest below uses one family per exercise type"
    base_flags = flagged(m)                     # as many families as the minimum of exercise types
    assert not any(code == low for code, _ in base_flags), base_flags
    assert (len(fams) < RULES["targetDistinctFamilies"]) == ((short, "C") in base_flags), base_flags
    # Several detailed activities of one family are one kind of exercise for the family count: enough
    # exercise types, one family. The manifest is valid, and the level is flagged.
    one_family = [x["id"] for x in active("detail") if x["primaryFamily"] == max(FAMILIES, key=lambda f: sum(1 for y in active("detail") if y["primaryFamily"] == f))]
    if len(one_family) >= RULES["minDistinctTaskTypes"] and RULES["recommendedDistinctFamilies"] > 1:
        c = copy.deepcopy(m)
        c["levels"]["C"]["tasks"] = [{"page":i+3,"type":t_,"family":next(x["primaryFamily"] for x in active("detail") if x["id"] == t_),"purpose":str(i)}
                                     for i, t_ in enumerate(one_family[:RULES["minDistinctTaskTypes"]])]
        if distinct_tasks(c["levels"]["C"]["tasks"]) >= RULES["minDistinctTaskTypes"]:
            assert not validate(c), validate(c)
            assert "no teaching reason is recorded" in flagged(c)[(low, "C")] and (low, "AB") not in flagged(c), flagged(c)
            c["variety"]["exceptions"] = [{"level": "C", "rule": "families", "reason": "one grammar point practised six ways this week"}]
            assert not validate(c), validate(c)
            assert "one grammar point practised six ways this week" in flagged(c)[(low, "C")], flagged(c)   # still for a person, with the reason
            c["variety"]["exceptions"][0]["level"] = "AB"                                              # a reason for another level does not cover this one
            assert "no teaching reason is recorded" in flagged(c)[(low, "C")], flagged(c)
    many = max(CROSSWALK, key=lambda i: len(CROSSWALK[i]))
    if len(CROSSWALK[many]) > 1:
        c = copy.deepcopy(m)
        keep = c["levels"]["C"]["tasks"][: RULES["recommendedDistinctFamilies"] - 2]
        spare = sorted(CROSSWALK[many] - {t_["family"] for t_ in keep})
        if len(spare) > 1:                      # counted by tag this would reach the recommendation; counted by activity it does not
            c["levels"]["C"]["tasks"] = keep + [{"page":3,"type":many,"family":f,"purpose":f} for f in spare[:2]]
            assert len({t_["family"] for t_ in c["levels"]["C"]["tasks"]}) == RULES["recommendedDistinctFamilies"]
            assert (low, "C") in flagged(c), flagged(c)
    assert family_flags({}) and family_flags({"levels": [], "variety": "x"}), "a manifest without tasks uses no family at all"
    for breakage in (lambda r: r["detail"][0].update(formerNames="Old name"),
                     lambda r: r["detail"][0].update(primaryFamily=r["family"][-1]["id"]) or r["family"][-1].update(status="retired")):
        c = copy.deepcopy(grown)
        breakage(c)
        assert registry_errors(c), "a broken registry was accepted"
    # Name history, on a registry of its own: whatever the live entries are called, now or one day.
    was = {"detail": [{"id": "VOC-01", "skill": "VOC", "name": "Second name", "formerNames": ["First name"]}]}
    def now(**change):
        return {"detail": [{"id": "VOC-01", "skill": "VOC", "name": "Second name", "formerNames": ["First name"], **change}]}
    assert not stability_errors(was, now()) and not stability_errors(was, now(name="Third name", formerNames=["First name", "Second name"]))
    assert stability_errors(was, now(formerNames=[])), "dropping an earlier name was not noticed"
    assert stability_errors(was, now(name="Third name")), "a rename without its old name was not noticed"
    assert stability_errors(was, now(skill="SPK")) and stability_errors(was, {"detail": []})
    # The measured template exists in the rules file exactly when the status says measured.
    role = {"role": "body", "font": "Synthetic Sans", "size": 14, "color": "#000000"}
    assert not template_token_errors({"status": "proposed"}) and not template_token_errors({"status": "measured", "tokens": [role]})
    assert template_token_errors({"status": "proposed", "tokens": [role]}), "proposed values were accepted as a template"
    for tokens in (None, [], [{**role, "size": "14"}], [{**role, "color": "black"}], [{**role, "role": " "}], [role, {**role, "role": "Body "}]):
        assert template_token_errors({"status": "measured", "tokens": tokens}), f"a measured template of {tokens} was accepted"
    assert policy_commit_errors("a" * 40, "HEAD") and policy_commit_errors("not a sha", "HEAD")
    # A checkout git cannot read must not pass as "no difference from policy".
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        def git(*a):
            return subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *a], cwd=tmp, capture_output=True, text=True)
        (Path(tmp) / "curriculum").mkdir()
        (Path(tmp) / "curriculum" / "worksheet-rules.json").write_text("{}\n", encoding="utf-8")
        (Path(tmp) / CHECKER_PATHS[0]).parent.mkdir(parents=True)
        (Path(tmp) / CHECKER_PATHS[0]).write_text("# synthetic checker\n", encoding="utf-8")
        if git("init", "-q").returncode == 0 and git("add", "-A").returncode == 0 and git("commit", "-q", "-m", "synthetic").returncode == 0:
            made = git("rev-parse", "HEAD").stdout.strip()
            assert not policy_commit_errors(made, "HEAD", root=tmp), policy_commit_errors(made, "HEAD", root=tmp)
            # A pilot names a candidate branch instead of main: the same proof of which rules were applied, worded as a candidate.
            assert not policy_commit_errors(made, "HEAD", root=tmp, candidate=True) and resolve_ref("HEAD", root=tmp) == made and resolve_ref("no-such-branch", root=tmp) is None
            (Path(tmp) / "curriculum" / "worksheet-rules.json").write_text('{"later": true}\n', encoding="utf-8")
            if git("commit", "-q", "-am", "later rules").returncode == 0:
                later = git("rev-parse", "HEAD").stdout.strip()
                behind = policy_commit_errors(later, made, root=tmp, candidate=True)     # the manifest names a commit the candidate does not contain
                assert any("is not part of the candidate" in e for e in behind) and not any("approved policy" in e for e in behind), behind
                assert any("approved policy" in e for e in policy_commit_errors(later, made, root=tmp)), "main keeps its own wording"
            # The checkers are part of "which rules were applied": an edited or an added checker is not the checker of that commit.
            tip = git("rev-parse", "HEAD").stdout.strip()
            (Path(tmp) / CHECKER_PATHS[0]).write_text("# synthetic checker, edited after the commit\n", encoding="utf-8")
            (Path(tmp) / CHECKER_PATHS[1]).write_text("# synthetic checker that was never committed\n", encoding="utf-8")
            for candidate in (False, True):
                edited = policy_commit_errors(tip, "HEAD", root=tmp, candidate=candidate)
                assert len(edited) == 2 and CHECKER_PATHS[0] in edited[0] and "that commit's checker" in edited[0] and CHECKER_PATHS[1] in edited[1], edited
            git("checkout", "--", CHECKER_PATHS[0])
            (Path(tmp) / CHECKER_PATHS[1]).unlink()
            assert not policy_commit_errors(tip, "HEAD", root=tmp), policy_commit_errors(tip, "HEAD", root=tmp)
            (Path(tmp) / ".git" / "index").write_bytes(b"not an index")
            damaged = policy_commit_errors(made, "HEAD", root=tmp)
            assert len(damaged) == 1 and "could not be compared" in damaged[0], damaged
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    clean = subprocess.run(["git", "status", "--porcelain", "--", *POLICY_PATHS, *CHECKER_PATHS], cwd=ROOT, capture_output=True, text=True)
    if head.returncode == 0 and clean.returncode == 0 and not clean.stdout.strip():
        assert not policy_commit_errors(head.stdout.strip(), "HEAD"), policy_commit_errors(head.stdout.strip(), "HEAD")
    print("Registry, documents and synthetic manifests are consistent; no real worksheet was checked.")


if __name__ == "__main__":
    try:
        if len(sys.argv) in (3, 4) and sys.argv[1] == "--check-policy-commit":
            errors = policy_commit_errors(*sys.argv[2:])
            print("\n".join(errors) if errors else "Policy commit is part of the approved branch; its rule files and documents match this checkout.")
            sys.exit(1 if errors else 0)
        if len(sys.argv) == 3 and sys.argv[1] == "--check-stability":
            errors = stability_errors(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")))
            print("\n".join(errors) if errors else "Every published activity ID is still present with the same meaning.")
            sys.exit(1 if errors else 0)
        if len(sys.argv) != 2:
            raise ValueError("expected a manifest path, --self-test, --inventory or --check-stability OLD.json")
        if sys.argv[1] == "--self-test":
            self_test()
        elif sys.argv[1] == "--inventory":
            for k in COLLECTIONS:
                print(f"{k}: {len(active(k))} active, {len(REG.get(k, [])) - len(active(k))} retired")
            print("bookReport with a proposed family (owner review pending):", sum(1 for x in active("bookReport") if x.get("proposedFamily")))
        else:
            manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
            errors = validate(manifest)
            if errors:
                print("\n".join(errors))
                sys.exit(1)
            for code, where, message in family_flags(manifest):
                print(f"REVIEW  {code}  {where}: {message}")
            print("STRUCTURAL MANIFEST PASS — independent artifact QA required")
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
        print("INVALID MANIFEST:", e)
        sys.exit(1)
