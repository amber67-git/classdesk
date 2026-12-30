"""Structural checks for the worksheet manifest, the activity registry and the policy documents.

Standard library only. This file never opens a PDF or an image: that is done by
worksheet-artifact-qa.py, which reuses the rules and the manifest checks defined here.

Two manifest contracts are read, chosen by `schemaVersion` and never converted into one another:
1 (also when absent) is the legacy split pack, 2 the complete pack of Core Principles §2.1.

    python3 .github/scripts/worksheet-qa.py manifest.json        check one manifest (failures, and REVIEW lines for a person)
    python3 .github/scripts/worksheet-qa.py --self-test          registry, documents and synthetic manifests
    python3 .github/scripts/worksheet-qa.py --inventory          current number of entries per collection
    python3 .github/scripts/worksheet-qa.py --check-stability OLD_REGISTRY.json
    python3 .github/scripts/worksheet-qa.py --check-policy-commit SHA [REF]    REF defaults to origin/main
"""
import json
import posixpath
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
PACK = RULES["completePack"]                    # manifest schemaVersion 2: one PDF per topic (Core Principles §2.1)
TEACHER_SECTIONS = {k for k, audience in PACK["sections"].items() if audience == "teacher"}     # their pages are never learning pages
ID_SHAPE = r"[A-Za-z0-9][A-Za-z0-9._-]*"        # a stable ID: ASCII, no spaces, never a page number
PLAN = RULES["vocabularyPlan"]                  # Core Principles §4.1: the recorded plan a person reviews; nothing here judges difficulty
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
SCHEMES = RULES["levelSchemes"]
LEGACY_SCHEME = SCHEMES["legacy"]
# The legacy scheme is the thresholds at the top of the rules file, gathered under the names a newer scheme uses.
LEGACY = {"levels": RULES["levels"], "minHomeworkPages": RULES["minHomeworkPages"], "minHomeworkPurposes": RULES["minHomeworkPurposes"],
          "planningMix": PLAN["planningMix"], "vocabularyStudyLayout": RULES["vocabularyStudyLayout"]}


def scheme_id(m):
    """The level scheme a manifest declares, or None when it names one the rules file does not hold.
    A manifest that names none is a legacy AB / C / DE pack: nothing written before the A–F scheme changes its meaning."""
    declared = m.get("levelScheme", LEGACY_SCHEME) if isinstance(m, dict) else LEGACY_SCHEME
    return declared if isinstance(declared, str) and isinstance(SCHEMES.get(declared), dict) else None


def scheme(m):
    """The rules of a manifest's level scheme. An unknown scheme is reported by validate(); the rest of the manifest
    is then read against the legacy rules so that every other fault is still named."""
    sid = scheme_id(m)
    return LEGACY if sid in (None, LEGACY_SCHEME) else SCHEMES[sid]


def tiers(m):
    """The levels of a manifest's scheme with their rules, in order."""
    return scheme(m)["levels"]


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
CHECKER_PATHS = (".github/scripts/worksheet-qa.py", ".github/scripts/worksheet-artifact-qa.py", ".github/scripts/production-gate.py",
                 ".github/scripts/production-step.py")     # what applies the rules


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


def activity_type_errors(sid, sch, core):
    """The activity types of each level (Core §7.4): the table for people is the list of the rules file, and the list keeps its own promises."""
    pool = sch.get("activityTypes")
    if pool is None:
        return []
    errors, where = [], f"worksheet-rules.json: levelSchemes.{sid}.activityTypes"
    part = re.search(r"^### 7\.4 .*?(?=^## )", core, re.M | re.S)
    text = part.group(0) if part else ""
    entry = {x["id"]: x for k in (*MAPPED, "family") for x in REG[k]}
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in text.splitlines() if line.startswith("|")]
    got = {r[0]: r[1:3] for r in rows if re.match(r"[A-Z] \(", r[0])}
    want = {f"{k} ({v['gradeAnchor']})": [", ".join(f"{x} {entry[x]['name'] if x in entry else '?'}" for x in pool[kind].get(k, [])) for kind in ("classwork", "homework")]
            for k, v in sch["levels"].items()}
    if got != want:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: the activity types of §7.4 differ from " + where)
    if f"**{pool['status'].upper()}**" not in text or f"share {pool['sharedTypesAsk']} or more" not in text:
        errors.append(f"WORKSHEET_CORE_PRINCIPLES.md: §7.4 gives another status or number of shared types than {where}")
    for level in sch["levels"]:
        work, home = pool["classwork"].get(level, []), pool["homework"].get(level, [])
        for x in (*work, *home):
            if x not in LIVE.name and x not in LIVE.families:
                errors.append(f"{where}: {level} names {x}, which is no active activity of the registry")
        if len(set(work)) != len(work) or len(set(home)) != len(home) or set(work) & set(home):
            errors.append(f"{where}: {level} lists a type twice, or for classwork and homework")
        if len(home) < 2 * sch["homeworkPages"] or len(work) < RULES["minDistinctTaskTypes"]:
            errors.append(f"{where}: {level} has too few types to rotate")
        if any(x.startswith("SPK-") for x in home):
            errors.append(f"{where}: {level} has a speaking type as homework, which cannot be checked on the page")
    return errors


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
    af, said = RULES["levelSchemes"]["af-v1"], {"above word": "image-above-word", "on left": "image-left-of-word"}
    m = re.search(r"A and B are picture cards \(image (above word|on left)\); C, D, E and F are lists \(image (above word|on left)\)\. F keeps the legacy D/E form of (\d+) pages, (\d+) words each", core)
    if not m or {**dict.fromkeys("AB", said[m.group(1)]), **dict.fromkeys("CDEF", said[m.group(2)])} != af["vocabularyStudyLayout"] or [int(m.group(3)), int(m.group(4))] != [af["levels"]["F"].get("vocabularyPages"), af["levels"]["F"].get("wordsPerVocabularyPage")]:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: the A–F vocabulary study layout differs from worksheet-rules.json")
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
    # The complete pack: the lifecycle statuses and the name shape of Core §2 and §2.1 are the ones the rules file enforces.
    listed = re.search(r"append exactly one current status before `\.pdf`: ([^.]+)\.", core)
    if not listed or re.findall(r"`_(\w+)`", listed.group(1)) != PACK["lifecycleStatuses"]:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: lifecycle statuses differ from completePack.lifecycleStatuses in worksheet-rules.json")
    shape = re.search(r"`(YYYY_MM_Www_Topic_Complete_Pack_Status\.pdf)`", core)
    if not shape or not all(re.fullmatch(PACK["filenamePattern"], shape.group(1).replace("YYYY", "2026").replace("MM", "12").replace("Www", "W03").replace("Status", x))
                            for x in PACK["lifecycleStatuses"]):
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: the complete-pack name shape of §2.1 does not match completePack.filenamePattern")
    readme = (ROOT / "curriculum/README.md").read_text(encoding="utf-8")
    for word in [*PACK["sections"], *PACK["dependencyStatuses"], *PACK["duplexModes"], *PACK["editionKinds"]]:
        if word not in readme:
            errors.append(f"curriculum/README.md: the complete-pack manifest does not explain “{word}” of worksheet-rules.json")
    refused = re.search(r"A legacy manifest that carries one of these fields is refused[^\n]*", readme)
    if not refused or set(re.findall(r"`(\w+)`", refused.group(0))) != {k for v in PACK["fieldsRefusedInLegacy"].values() for k in v}:
        errors.append("curriculum/README.md: the fields refused in a legacy manifest differ from completePack.fieldsRefusedInLegacy in worksheet-rules.json")
    # The vocabulary plan (Core §4.1): the mix quoted in the principles is the one the rules file holds, and the README
    # explains every value a plan may carry and the week from which a plan is owed.
    quoted = {k: {"core": int(a), "topic": int(b), "challenge": int(c)} for k, a, b, c in re.findall(r"\b(AB|C|DE) Core (\d+) / Topic (\d+) / Challenge (\d+)", core)}
    if quoted != PLAN["planningMix"]:
        errors.append("WORKSHEET_CORE_PRINCIPLES.md: the planning mix of §4.1 differs from vocabularyPlan.planningMix in worksheet-rules.json")
    # The level schemes (Core §4.3): the table of the principles, the table of the README and the rules file say the same.
    for sid, sch in SCHEMES.items():
        if not isinstance(sch, dict) or not isinstance(sch.get("levels"), dict):
            continue                            # the legacy scheme is the thresholds compared above
        want = {k: (v["gradeAnchor"], *(sch["planningMix"][k][r] for r in PLAN["roles"]), v["coreWords"]) for k, v in sch["levels"].items()}
        rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in core.split("### 4.3", 1)[-1].splitlines() if line.startswith("|")]
        got = {r[0]: (r[1], int(r[4]), int(r[5]), int(r[6]), int(r[7])) for r in rows if r[0] in want and len(r) == 9 and all(x.isdigit() for x in r[4:8])}
        if got != want:
            errors.append(f"WORKSHEET_CORE_PRINCIPLES.md: the level table of §4.3 differs from levelSchemes.{sid} in worksheet-rules.json")
        part = re.search(r"^### Level schemes.*?(?=^### )", readme, re.M | re.S)
        rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in (part.group(0) if part else "").splitlines() if line.startswith("|")]
        got = {r[0]: (r[1], *(int(x) for x in r[3].split(" / ")), int(r[2]), r[4]) for r in rows if r[0] in want and len(r) == 5 and r[2].isdigit()}
        if got != {k: (*v, sch["levels"][k]["activityBand"]) for k, v in want.items()}:
            errors.append(f"curriculum/README.md: the level scheme table differs from levelSchemes.{sid} in worksheet-rules.json")
        for word in (f'"{sid}"', str(sch["studentPages"]), "levelScheme", *sch["activityBands"], "roleLabels", *(["pageExtension", *sch["pageExtension"]["uses"]] if "pageExtension" in sch else [])):
            if word not in (part.group(0) if part else ""):
                errors.append(f"curriculum/README.md: the level scheme section does not explain {word} of worksheet-rules.json")
        if any(sum(sch["planningMix"][k].values()) != v["coreWords"] or k not in sch["activityBands"].get(v["activityBand"], []) for k, v in sch["levels"].items()) \
                or sorted(x for b in sch["activityBands"].values() for x in b) != sorted(sch["levels"]) or sch["homeworkPages"] >= sch["studentPages"] \
                or not set(sch.get("pageExtension", {}).get("levels", [])) <= set(sch["levels"]):
            errors.append(f"worksheet-rules.json: levelSchemes.{sid} contradicts itself (planning mix, activity bands or page counts)")
        errors += activity_type_errors(sid, sch, core)
    section = re.search(r"^### Vocabulary plan.*?(?=^### )", readme, re.M | re.S)
    told = section.group(0) if section else ""
    start = PLAN["appliesFrom"]
    for word in [*PLAN["roles"], *PLAN["provenances"], *PLAN["partsOfSpeech"], *PLAN["expectedOutcomes"], *PLAN["statuses"], *PLAN["calibrationReviewIds"],
                 f"{start['year']}-{start['month']:02d} W{start['week']:02d}",
                 *(" / ".join(str(PLAN["planningMix"][k][r]) for r in PLAN["roles"]) for k in RULES["levels"])]:
        if word not in told:
            errors.append(f"curriculum/README.md: the vocabulary plan section does not explain “{word}” of worksheet-rules.json")
    if not all(f"`{ref}`" in readme for ref in RULES["approvedRefs"]):
        errors.append("curriculum/README.md: the approved branch of --approved-ref differs from approvedRefs in worksheet-rules.json")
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


def schema(m):
    """Which contract a manifest follows: 1 = the legacy split pack (also when the field is absent),
    2 = the complete pack. Any other value is no contract at all. Nothing is ever converted from one to the other."""
    v = m.get("schemaVersion", 1) if isinstance(m, dict) else None
    return v if v in (1, 2) and not isinstance(v, bool) else None


def contract(m):
    """The contract a result was produced under, in words for the report."""
    if schema(m) == 2:
        return "complete pack (schemaVersion 2): the candidate contract of Core Principles §2.1, pending the owner's approval on main"
    return "legacy split pack (schemaVersion 1): this result cannot certify a complete-pack export"


def page_layout(m):
    """Physical pages of each file, in order: the print segments of a file follow one another.

    In a complete pack a page belongs to its print segment: it takes the segment's section, and,
    unless it says otherwise, the level of a student segment and the segment's orientation."""
    layout = {}
    complete = schema(m) == 2
    for n, s in enumerate(m.get("printSegments", [])):
        for i, p in enumerate(s.get("pages", [])):
            row = {**p, "segment": n, "indexInSegment": i}
            if complete:
                row["section"] = s.get("section")
                if s.get("section") == "student" and "level" not in p and "levels" not in p and isinstance(s.get("level"), str):
                    row["level"] = s["level"]
                if "orientation" not in p and isinstance(s.get("orientation"), str):
                    row["orientation"] = s["orientation"]
            layout.setdefault(s.get("file"), []).append(row)
    return layout


def page_levels(page):
    """The levels a page is for: `levels` for a page shared by several, else its single `level`."""
    if isinstance(page.get("levels"), list):
        return [x for x in page["levels"] if isinstance(x, str)]
    return [page["level"]] if isinstance(page.get("level"), str) else []


def asset_file(asset):
    """One spelling per illustration file: art/x.png and art/./x.png are the same file."""
    return posixpath.normpath(asset.strip().replace("\\", "/")) if isinstance(asset, str) and asset.strip() else asset


def legacy_only_fields(m):
    """Fields of the complete pack found in a manifest that is read as a legacy split pack."""
    only = PACK["fieldsRefusedInLegacy"]
    levels = [d for d in m["levels"].values() if isinstance(d, dict)] if isinstance(m.get("levels"), dict) else []
    rows = lambda d, key: [x for x in d.get(key, []) if isinstance(x, dict)] if isinstance(d.get(key), list) else []
    segments = rows(m, "printSegments")
    return sorted({k for k in only["manifest"] if k in m} | {k for s in segments for k in only["segment"] if k in s}
                  | {k for d in levels for k in only["level"] if k in d}
                  | {k for d in levels for t in rows(d, "tasks") for k in only["task"] if k in t}
                  | {k for d in levels for w in rows(d, "coreWords") for k in only["coreWord"] if k in w})


def worksheet_file(m):
    """The PDF that holds the learning pages: the only file of a complete pack, the _Worksheet file of a split pack."""
    if schema(m) == 2:
        names = [f.get("name") for f in m.get("files", []) if isinstance(f, dict)]
        return names[0] if len(names) == 1 and isinstance(names[0], str) and names[0] else None
    names = [f.get("name", "") for f in m.get("files", []) if str(f.get("name", "")).endswith("_Worksheet.pdf")]
    return names[0] if len(names) == 1 else None


def pack_period(m):
    """(year, month, week of the month) as the name of the worksheet file gives them, or None when the
    name is not one of the two name shapes."""
    name = worksheet_file(m) if isinstance(m, dict) and isinstance(m.get("files"), list) and all(isinstance(f, dict) for f in m["files"]) else None
    if not isinstance(name, str) or not re.fullmatch(PACK["filenamePattern"] if schema(m) == 2 else RULES["filenamePattern"], name):
        return None
    year, month, week = name.split("_")[:3]
    return int(year), MONTHS.index(month) + 1 if month in MONTHS else int(month), int(week.lstrip("W"))


def plan_required(m):
    """The vocabulary plan is owed from the week the owner set (Core §4.1). Earlier packs are read as they are:
    nothing is asked of them, and nothing about their vocabulary calibration is certified either."""
    start, period = PLAN["appliesFrom"], pack_period(m)
    return period is not None and period >= (start["year"], start["month"], start["week"])


def plan_targets(m, level):
    """The recorded targets of one level, or None when the manifest carries no plan for it."""
    plan = m.get("vocabularyPlan") if isinstance(m, dict) else None
    d = plan.get("levels", {}).get(level) if isinstance(plan, dict) and isinstance(plan.get("levels"), dict) else None
    return [t for t in d["targets"] if isinstance(t, dict)] if isinstance(d, dict) and isinstance(d.get("targets"), list) else None


def target_sense(t):
    """What a target id stands for: lemma, sense and part of speech, compared without case or stray spaces."""
    return tuple(" ".join(str(t.get(k, "")).split()).casefold() for k in ("lemma", "sense", "pos"))


def study_words(m, level):
    """The core words of a level (the book-study slots), as the plan must name them."""
    d = m.get("levels", {}).get(level) if isinstance(m.get("levels"), dict) else None
    words = d.get("coreWords") if isinstance(d, dict) else None
    return [str(w.get("word", "")).strip().casefold() for w in words if isinstance(w, dict)] if isinstance(words, list) else []


def vocabulary_plan_errors(m):
    """The recorded vocabulary plan of Core Principles §4.1: every core word has one target, each target says
    what it is (lemma, sense, part of speech), where it comes from, which instructional role it has, why it
    is at this difficulty, what the learner is expected to do with it, whether it is new, and whether it may
    be assessed. This checks that the record is complete and does not contradict itself. Whether a role, a
    rationale or an expected outcome is right is the review of a person (VOC-01, VOC-03, LVL-01).

    Every line starts with VOC-01, the check the record belongs to: a faulty plan keeps the pack NOT READY,
    and the files can still be measured."""
    plan = m.get("vocabularyPlan")
    if plan is None:
        return [f"VOC-01: vocabulary plan missing: packs from {PLAN['appliesFrom']['year']}-{PLAN['appliesFrom']['month']:02d} W{PLAN['appliesFrom']['week']:02d} on record it (Core §4.1); "
                f"without it {', '.join(PLAN['calibrationReviewIds'])} are NOT CHECKED, not PASS"] if plan_required(m) else []
    errors = []

    def check(ok, msg):
        if not ok and "VOC-01: vocabulary plan: " + msg not in errors:
            errors.append("VOC-01: vocabulary plan: " + msg)

    def text(v):
        return isinstance(v, str) and v.strip() != ""

    if not isinstance(plan, dict):
        return ["VOC-01: vocabulary plan: must be an object with version, comparedPacks and levels"]
    check(text(plan.get("version")), "version")
    compared = plan.get("comparedPacks")
    check(isinstance(compared, list) and all(text(p) for p in compared)
          and (len({" ".join(p.split()).casefold() for p in compared}) >= RULES["minPreviousPacksReviewed"] or text(plan.get("baselineNote"))),
          "name the earlier packs each level was compared with, or record in baselineNote why fewer exist")
    levels = plan.get("levels") if isinstance(plan.get("levels"), dict) else {}
    check(set(levels) == set(tiers(m)), "one entry per level")
    meaning = {}                                # target id → what it stands for, across the levels of this pack
    for level in tiers(m):
        d = levels.get(level) if isinstance(levels.get(level), dict) else {}
        listed = d.get("targets")
        targets = plan_targets(m, level) or []
        check(isinstance(listed, list) and len(targets) == len(listed), level + ": targets")
        check(all(d.get(k) is None or text(d.get(k)) for k in ("mixReason", "sourceException")), level + ": mixReason and sourceException are sentences when recorded")
        core = study_words(m, level)
        extension = m.get("levels", {}).get(level, {}).get("extensionWords", []) if isinstance(m.get("levels"), dict) and isinstance(m["levels"].get(level), dict) else []
        extra = {str(w).strip().casefold() for w in (extension if isinstance(extension, list) else [])}
        words = [str(t.get("word", "")).strip().casefold() for t in targets]
        check(all(words.count(w) == 1 for w in core), level + ": every core word needs exactly one target")
        check(len(set(words)) == len(words) and all(w in core or w in extra for w in words),
              level + ": a target that is not a core word must be one of the level's extensionWords, once")
        ids = [t.get("id") for t in targets]
        check(all(isinstance(i, str) and re.fullmatch(ID_SHAPE, i) for i in ids) and len(set(ids)) == len(ids), level + ": every target needs its own stable id")
        senses = [target_sense(t) for t in targets]
        check(len(set(senses)) == len(senses), level + ": two targets carry the same lemma and sense")
        for t in targets:
            check(text(t.get("lemma")) and text(t.get("sense")) and t.get("pos") in PLAN["partsOfSpeech"], level + ": lemma, sense and part of speech")
            check(t.get("instructionalRole") in PLAN["roles"], level + ": instructional role")
            check(t.get("provenance") in PLAN["provenances"] and (t.get("provenance") != "book" or text(t.get("sourceLocation"))),
                  level + ": provenance, and for a book word where it is in the book")
            check(text(t.get("difficultyRationale")), level + ": difficulty rationale")
            check(t.get("expectedOutcome") in PLAN["expectedOutcomes"], level + ": expected outcome")
            check(isinstance(t.get("spellingRequired"), bool) and isinstance(t.get("assessmentEligible"), bool), level + ": spellingRequired and assessmentEligible are true or false")
            history = t.get("reviewHistory", [])
            recorded = isinstance(history, list) and all(isinstance(h, dict) and text(h.get("pack")) for h in history)
            check(t.get("status") in PLAN["statuses"] and recorded and bool(history) == (t.get("status") == "review"),
                  level + ": a review target names the earlier packs in reviewHistory; a new target, or one with unknown history, has none")
            if t.get("instructionalRole") in PLAN["optionalRoles"]:
                check(t.get("assessmentEligible") is False and t.get("spellingRequired") is False,
                      level + ": a Challenge target is optional: not assessment-eligible, no required spelling")
            if isinstance(t.get("id"), str) and meaning.setdefault(t["id"], target_sense(t)) != target_sense(t):
                check(False, f"target id {t['id']} stands for another lemma, sense or part of speech in another level")
    return errors


def role_mix(targets, core):
    """How many study-slot targets carry each instructional role, in the order of the rules file."""
    slot = [t for t in targets if str(t.get("word", "")).strip().casefold() in core]
    return {r: sum(1 for t in slot if t.get("instructionalRole") == r) for r in PLAN["roles"]}


def vocabulary_flags(m):
    """Lines for a person about a recorded vocabulary plan: (code, level, message). Nothing here is a failure,
    and nothing here says a word is too hard or too easy.

    The mix of roles is a planning default: another mix is shown with its recorded reason. A study slot
    filled from outside the book needs the owner's exception. Spelling is not the default for a Topic word."""
    flags = []
    if not isinstance(m, dict) or m.get("vocabularyPlan") is None or vocabulary_plan_errors(m):
        return flags
    levels = m["vocabularyPlan"]["levels"]
    standalone = schema(m) == 2 and isinstance(m.get("pack"), dict) and m["pack"].get("dependency") == "STANDALONE"
    for level in tiers(m):
        targets, core = plan_targets(m, level), study_words(m, level)
        mix, default = role_mix(targets, core), scheme(m)["planningMix"][level]
        say = lambda x: " / ".join(f"{r.capitalize()} {x[r]}" for r in PLAN["roles"])
        if mix != default:
            reason = levels[level].get("mixReason")
            flags.append(("VOC-01/mix-differs-from-planning-default", level, f"the study list is {say(mix)}; the planning default is {say(default)} — "
                          + (f"reason in the plan: {reason}" if reason else "no reason is recorded in mixReason: record it before approval")))
        outside = sorted(t["word"] for t in targets if str(t["word"]).strip().casefold() in core and t["provenance"] != "book")
        if outside and not standalone:
            why = levels[level].get("sourceException")
            flags.append(("VOC-01/study-slot-not-from-book", level, f"{', '.join(outside)}: a study slot is filled from outside the book — "
                          + (f"exception in the plan: {why}" if why else "no owner-approved exception is recorded in sourceException: record it before approval")))
        spelled = sorted(t["word"] for t in targets if t["instructionalRole"] == "topic" and t["spellingRequired"])
        if spelled:
            flags.append(("VOC-03/topic-spelling-required", level, f"{', '.join(spelled)}: spelling is required for a Topic target; the default is comprehension without compulsory spelling — "
                          "confirm it is assigned on purpose"))
    return flags


def complete_pack_errors(m, layout, main):
    """Rules of the complete pack (schemaVersion 2) that the split pack does not have: identity and
    lifecycle, the order and the ranges of the print segments, teacher-only pages, stable IDs,
    learning targets that keep language and thinking apart, and facing pages."""
    errors = []

    def check(ok, msg):
        if not ok and msg not in errors:
            errors.append(msg)

    def text(v):
        return isinstance(v, str) and v.strip() != ""

    def ident(v):
        return isinstance(v, str) and re.fullmatch(ID_SHAPE, v) is not None

    def whole(v):
        return isinstance(v, int) and not isinstance(v, bool)

    pack = m.get("pack") if isinstance(m.get("pack"), dict) else {}
    check(ident(pack.get("id")), "pack id: a stable ASCII id is required")
    edition = pack.get("edition") if isinstance(pack.get("edition"), dict) else {}
    check(ident(edition.get("id")) and edition.get("kind") in PACK["editionKinds"] and text(edition.get("version")), "edition: id, kind and version")
    check(pack.get("dependency") in PACK["dependencyStatuses"], "dependency status")
    rights = pack.get("rights") if isinstance(pack.get("rights"), dict) else {}
    check(set(rights) == set(PACK["rightsScopes"]) and all(v in PACK["rightsStatuses"] for v in rights.values()),
          "rights: one status per scope; unknown is a status, cleared is a claim")
    life = pack.get("lifecycle") if isinstance(pack.get("lifecycle"), dict) else {}
    status = life.get("status")
    check(status in PACK["lifecycleStatuses"], "lifecycle status")
    files = [f for f in m.get("files", []) if isinstance(f, dict)]
    named = re.fullmatch(PACK["filenamePattern"], str(main or ""))
    if named and status in PACK["lifecycleStatuses"]:
        check(named.group(2) == status, "lifecycle: the file name carries another status than pack.lifecycle.status")
    # A status is a claim about evidence, never a way of naming a file.
    proof = life.get("evidence") if isinstance(life.get("evidence"), dict) else {}
    if status in PACK["verifiedStatuses"]:
        check(RULES["templateTokens"]["status"] == "measured", "lifecycle: " + status + " needs the measured template; the style tokens are only proposed")
        check(all(text(proof.get(k)) for k in PACK["verifiedEvidence"]), "lifecycle: " + status + " needs recorded evidence: " + ", ".join(PACK["verifiedEvidence"]))
        check(len(files) == 1 and proof.get("artifactSha256") == files[0].get("sha256"), "lifecycle: the evidence names another file than the one in this manifest")
    if status == PACK["verifiedStatuses"][-1]:
        check(all(text(proof.get(k)) for k in PACK["publicationEvidence"]), "lifecycle: " + status + " needs recorded evidence: " + ", ".join(PACK["publicationEvidence"]))
        check(pack.get("distributionScope") in PACK["rightsScopes"] and rights.get(pack.get("distributionScope")) == "cleared",
              "lifecycle: " + status + " needs cleared rights for its distribution scope")

    levels = list(tiers(m))
    rules = scheme(m)
    bands, banded = rules.get("activityBands"), set()
    segments = [s for s in m.get("printSegments", []) if isinstance(s, dict)]
    ids = [s.get("id") for s in segments]
    check(all(ident(i) for i in ids) and len(set(ids)) == len(ids), "print segment IDs: every segment needs its own stable id")
    first, order = 1, []
    for s in segments:
        section = s.get("section")
        pages = [p for p in s.get("pages", []) if isinstance(p, dict)]
        last = first + len(pages) - 1
        check(section in PACK["sections"], "unknown section: a complete pack holds teacher-guide, student, answer-key and activity segments only")
        check(s.get("range") == [first, last], "print segment range is stale: it differs from the pages the segment lists")
        check(text(s.get("bookmark")), "bookmark: every print segment names its PDF bookmark")
        check(s.get("orientation") in ("portrait", "landscape"), "print segment orientation")
        check(s.get("duplex") in PACK["duplexModes"], "print segment duplex mode")
        check(all(p.get("orientation", s.get("orientation")) == s.get("orientation") for p in pages), "mixed orientation in one print segment")
        check(s.get("duplex") != "simplex" or not any(p.get("kind") in ("menu-front", "menu-back") for p in pages),
              "menu: its outside and inside are the two sides of one sheet, so its print segment cannot be simplex")
        for p in pages:
            purpose = p.get("purpose", "other")
            if section in TEACHER_SECTIONS:
                # A blank back may leave its purpose out. Named, it is the purpose of its section: a blank page that
                # claims a student purpose would be counted as a learning page with nothing on it to measure.
                check(purpose == section or (p.get("kind") == "blank" and "purpose" not in p), "teacher segment: every page carries the purpose of its section")
            else:
                check(purpose not in TEACHER_SECTIONS, "teacher-only page inside a student print range")
            if section == "student":
                check(page_levels(p) in ([], [s.get("level")]), "student segment: a page is marked for another level than its segment")
        if section == "student" and rules.get("studentPages"):
            # Blank backs for duplex printing are not instructional pages; teacher pages, keys and the shared activity material are other segments.
            # A prop inside the range (a menu, a page of activity material) is not an instructional page either.
            instructional = [p.get("kind") not in ("blank", "menu-front", "menu-back") and p.get("purpose") != "activity" for p in pages]
            taught = sum(instructional)
            level, rule = s.get("level"), rules.get("pageExtension", {})
            record = m["levels"].get(level, {}) if isinstance(m.get("levels"), dict) and isinstance(level, str) else {}
            if isinstance(record, dict) and "pageExtension" in record:
                # More pages are allowed only where the scheme says so, with the reason and the use of every added page written down.
                more = record["pageExtension"] if isinstance(record["pageExtension"], dict) else {}
                added = more.get("addedPages") if isinstance(more.get("addedPages"), list) else []
                first = s["range"][0] if isinstance(s.get("range"), list) and s["range"] and isinstance(s["range"][0], int) else 0
                learning = {first + i for i, p in enumerate(pages) if instructional[i] and p.get("purpose") != "homework"}
                numbers = [x.get("page") if isinstance(x, dict) and type(x.get("page")) is int else None for x in added]
                check(level in rule.get("levels", []), f"page extension: only levels {', '.join(rule.get('levels', []))} may have more than {rules['studentPages']} instructional pages")
                check(isinstance(more.get("reason"), str) and len(more["reason"].split()) >= 4, "page extension: the pedagogical reason is recorded in a sentence")
                check(len(added) > 0 and taught == rules["studentPages"] + len(added) and len(set(numbers)) == len(numbers) and set(numbers) <= learning
                      and all(isinstance(x, dict) and x.get("use") in rule.get("uses", []) for x in added),
                      "page extension: every page above the standard number is listed once with its use (" + ", ".join(rule.get("uses", [])) + "); homework is not extended")
            else:
                check(taught == rules["studentPages"],
                      f"student segment: each level has exactly {rules['studentPages']} instructional pages, blank backs not counted")
        if section == "activity":
            named_bands = s["bands"] if isinstance(s.get("bands"), list) else [s.get("band")] if "band" in s else []
            if bands:
                ok = bool(named_bands) and all(isinstance(b, str) and b in bands for b in named_bands) and len(set(named_bands)) == len(named_bands) and not ("band" in s and "bands" in s)
                check(ok, "activity segment: it names its activity band (" + ", ".join(bands) + "), or the bands that share it")
                if any(p.get("kind") != "blank" for p in pages):       # blank backs alone are not activity material
                    banded.update(b for b in named_bands if isinstance(b, str))
            else:
                check(not named_bands and "bands" not in s, "activity band: this level scheme has no activity bands")
        else:
            check("band" not in s and "bands" not in s, "activity band: only an activity segment names a band")
        covers = s["levels"] if section == "answer-key" and isinstance(s.get("levels"), list) else [s.get("level")]
        if section in ("student", "answer-key"):
            check(bool(covers) and all(x in levels for x in covers), "print segment level: a student or answer-key segment names its level")
        else:
            check("level" not in s and "levels" not in s, "print segment level: the teacher guide and the activity pack belong to no single level")
        if section == "answer-key":
            # Each key is read for its own level. In a segment that several levels share, the page says whose key it is.
            named = [x for x in covers if isinstance(x, str)]
            check(all(set(page_levels(p)) <= set(named) for p in pages), "answer key: a page is marked for a level its segment does not cover")
            check(len(named) < 2 or all(p.get("kind") == "blank" or page_levels(p) for p in pages),
                  "answer key: in a segment shared by levels, every key page names its level")
        order.append((section, covers))
        first = last + 1
    sections = [section for section, _ in order]
    check(sections[:1] == ["teacher-guide"] and sections.count("teacher-guide") == 1, "complete pack order: one General Teacher Guide, first")
    check([c[0] for section, c in order if section == "student"] == levels, "complete pack order: one student segment per level, in the order " + ", ".join(levels))
    check(sorted((x for section, c in order if section == "answer-key" for x in c), key=str) == sorted(levels),
          "answer key: every level has exactly one teacher-only answer key segment")
    for i, (section, covers) in enumerate(order):
        if section == "answer-key":
            check(all(("student", [x]) in order[:i] for x in covers), "answer key: it comes after the student segment of its level")
        if section == "activity":
            check("student" not in sections[i:], "complete pack order: the shared activity pack comes after the student segments")
    if bands:
        check(banded >= set(bands), "activity pack: activity material for each band: " + ", ".join(bands))

    file_pages = layout.get(main, [])

    def teacher_page(n):
        return whole(n) and 0 < n <= len(file_pages) and file_pages[n - 1].get("section") in TEACHER_SECTIONS

    item_ids, module_ids, asset_ids = [], [], {}
    coupled = "a language level is not a grade or an age: record age and grade suitability per task, with evidence"
    for level in levels:
        d = m.get("levels", {}).get(level, {}) if isinstance(m.get("levels"), dict) else {}
        d = d if isinstance(d, dict) else {}
        module_ids.append(d.get("moduleId"))
        check(not set(d) & set(PACK["levelKeysRefused"]), coupled)
        tasks = [t for t in d.get("tasks", []) if isinstance(t, dict)]
        named_pages = [p.get("page") for p in d.get("homework", []) if isinstance(p, dict)] + [t.get("page") for t in tasks if t.get("file", main) == main]
        check(not any(teacher_page(n) for n in named_pages), "teacher-only page counted as a student learning page")
        for t in tasks:
            item_ids.append(t.get("id"))
            check(not set(t) & (set(PACK["levelKeysRefused"]) - {"age"}), coupled)
            check(text(t.get("languageTarget")) and text(t.get("cognitiveOperation")),
                  level + ": learning targets: every task records its language target and its cognitive operation, separately")
            pre = t.get("prerequisites", [])
            check(isinstance(pre, list) and all(text(x) for x in pre), level + ": conceptual prerequisites are a list of statements")
            age = t.get("age", "unknown")
            check(age == "unknown" or (isinstance(age, dict) and whole(age.get("min")) and whole(age.get("max")) and 0 < age["min"] <= age["max"] and text(age.get("evidence"))),
                  level + ": age suitability is unknown, or a range of whole years with its evidence")
            grade = t.get("gradeSuitability", "unknown")
            check(grade == "unknown" or (isinstance(grade, list) and bool(grade) and all(
                isinstance(g, dict) and text(g.get("jurisdiction")) and text(g.get("grades")) and text(g.get("evidence")) for g in grade)),
                level + ": grade suitability is unknown, or names a jurisdiction, the grades and the evidence")
        for w in d.get("coreWords", []):
            if isinstance(w, dict):
                asset_ids.setdefault(w.get("assetId"), set()).add(asset_file(w.get("asset")))
    check(all(ident(i) for i in item_ids) and len(set(item_ids)) == len(item_ids), "item IDs: every task needs its own stable id")
    check(all(ident(i) for i in module_ids) and len(set(module_ids)) == len(module_ids), "module IDs: every level needs its own stable moduleId")
    check(all(ident(i) for i in asset_ids) and all(len(v) == 1 for v in asset_ids.values())
          and len({a for v in asset_ids.values() for a in v}) == len(asset_ids), "asset IDs: every core-word illustration needs a stable assetId, one per file")

    spreads = m.get("spreads", [])
    check(isinstance(spreads, list), "spreads must be a list")
    by_id = {s.get("id"): s for s in segments}
    for sp in spreads if isinstance(spreads, list) else []:
        sp = sp if isinstance(sp, dict) else {}
        pages = by_id.get(sp.get("segment"), {}).get("pages", [])
        left, right = sp.get("left"), sp.get("right")
        # Local page 1 of a print segment is a right-hand page on its own; 2-3, 4-5 … face each other.
        check(whole(left) and whole(right) and left > 0 and left % 2 == 0 and right == left + 1 and right <= len(pages)
              and all(isinstance(pages[x - 1], dict) and pages[x - 1].get("kind") != "blank" for x in (left, right)) and text(sp.get("purpose")),
              "facing pair: left is an even local page and right the next page of the same print segment, neither blank, with its purpose")
    return errors


def pack_flags(m):
    """Lines for a person about a complete pack: (code, where, message). Nothing here is a failure."""
    flags = []
    if schema(m) != 2:
        return flags
    segments = [s for s in m.get("printSegments", []) if isinstance(s, dict)]
    for i, s in enumerate(segments):
        if s.get("section") != "answer-key":
            continue
        before = segments[i - 1] if i else {}
        covers = s["levels"] if isinstance(s.get("levels"), list) else [s.get("level")]
        if before.get("section") != "student" or [before.get("level")] != covers:
            flags.append(("PDF-02/answer-key-placement", str(s.get("id")), "this answer key does not directly follow the student segment of its level; "
                          "after each level is the candidate default — confirm the arrangement with the owner"))
    return flags


def validate(m):
    errors = []
    def check(ok, msg):
        if not ok:
            errors.append(msg)
    if not isinstance(m, dict):
        return ["manifest must be a JSON object"]
    version = schema(m)
    check(version is not None, "schemaVersion: 1 (legacy split pack, also when absent) or 2 (complete pack)")
    check(m.get("policyVersion") == RULES["version"], "policy version")
    check(bool(re.fullmatch(r"[0-9a-f]{40}", str(m.get("policyCommit", "")))), "policy commit SHA")
    sid, rules = scheme_id(m), scheme(m)
    check(sid is not None, "level scheme: unknown; a manifest names a scheme of worksheet-rules.json, or none for a legacy AB / C / DE pack")
    need = rules.get("requiresSchemaVersion")
    check(need is None or version == need, f"level scheme: {sid} is recorded as a complete pack (schemaVersion {need}); a legacy split pack keeps the legacy levels")
    check(set(m.get("levels", {})) == set(rules["levels"]), "level keys")
    layout = page_layout(m)
    main = worksheet_file(m)
    check(main is not None, "complete pack: exactly one PDF" if version == 2 else "exactly one file must end in _Worksheet.pdf")

    def content(file, n):
        # Blank backs and cut-out sheets are never homework or exercise pages; neither is a teacher-only page.
        pages = layout.get(file)
        return (pages is not None and isinstance(n, int) and not isinstance(n, bool) and 0 < n <= len(pages) and pages[n - 1].get("kind") == "normal"
                and pages[n - 1].get("section") not in TEACHER_SECTIONS)

    def of_level(file, n, level):
        # A task or homework page must say whose it is: a page marked for another level, or for none,
        # cannot be counted here. A page for several levels lists them in `levels`.
        if not content(file, n):
            return True                         # reported as not a content page
        return level in page_levels(layout[file][n - 1])
    for pages in layout.values():
        for page in pages:
            check(page.get("level") is None or page["level"] in rules["levels"], "unknown page level")
            check(page.get("levels") is None or (isinstance(page["levels"], list) and bool(page["levels"]) and all(isinstance(x, str) for x in page["levels"])
                                                 and set(page["levels"]) <= set(rules["levels"])), "unknown page level")
            check(page.get("level") is None or page.get("levels") is None, "a page names its level with level or with levels, not both")
    check(isinstance(m.get("topic"), str) and m["topic"].strip() != "", "weekly topic missing")
    variety = m.get("variety") if isinstance(m.get("variety"), dict) else {}
    earlier = variety.get("previousPacks")
    check(isinstance(earlier, list) and all(isinstance(p, str) and p.strip() for p in earlier)
          and (len({" ".join(p.split()).casefold() for p in earlier}) >= RULES["minPreviousPacksReviewed"] or (isinstance(variety.get("note"), str) and variety["note"].strip() != "")),
          "variety review: name the earlier packs that were compared, or say why fewer exist")
    exceptions = variety.get("exceptions", [])
    check(isinstance(exceptions, list) and all(isinstance(e, dict) and e.get("level") in rules["levels"] and e.get("rule") in RULES["varietyExceptionRules"]
                                               and isinstance(e.get("reason"), str) and e["reason"].strip() != "" for e in exceptions)
          and len({(e.get("level"), e.get("rule")) for e in exceptions if isinstance(e, dict)}) == len(exceptions),
          "variety exception: each names a level, a rule that allows one, and the teaching reason, once")
    tokens = m.get("styleTokens", [])
    check(isinstance(tokens, list) and all(isinstance(t, dict) and isinstance(t.get("role"), str) and t["role"].strip() for t in tokens)
          and len({t["role"].strip().casefold() for t in tokens if isinstance(t, dict) and isinstance(t.get("role"), str)}) == len(tokens),
          "style tokens: one entry per role")
    paragraph_assigned = False
    for level, rule in rules["levels"].items():
        d = m.get("levels", {}).get(level, {})
        words = d.get("coreWords", [])
        names = [w.get("word", "").strip().casefold() for w in words]
        check(len(names) == rule["coreWords"] and len(set(names)) == len(names) and all(names), level + ": core words")
        check(all(isinstance(w.get("asset"), str) and w["asset"].strip() for w in words), level + ": illustration declarations")
        vp = d.get("vocabularyPages", [])
        check(len(vp) == rule["vocabularyPages"] if "vocabularyPages" in rule else 1 <= len(vp) <= rules["maxVocabularyPages"], level + ": vocabulary page count")
        check(sorted(str(x).strip().casefold() for p in vp for x in p) == sorted(names), level + ": vocabulary page mapping")
        if "wordsPerVocabularyPage" in rule:
            check(all(len(p) == rule["wordsPerVocabularyPage"] for p in vp), level + ": words per page")
        hw = d.get("homework", [])
        homework_pages = len({p.get("page") for p in hw if isinstance(p.get("page"), int) and p["page"] > 0})
        # The legacy tiers have a minimum; a scheme with a fixed student segment has an exact number.
        check(homework_pages == rules["homeworkPages"] if "homeworkPages" in rules else homework_pages >= rules["minHomeworkPages"], level + ": homework pages")
        check(len({p.get("purpose", "").strip().casefold() for p in hw if p.get("purpose", "").strip()}) >= rules["minHomeworkPurposes"], level + ": homework purposes")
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
        check(bool(re.fullmatch(PACK["filenamePattern"] if version == 2 else RULES["filenamePattern"], str(f.get("name", "")))), "filename")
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
            check(pages[i].get("purpose", "other") in (PAGE_PURPOSES | TEACHER_SECTIONS if version == 2 else PAGE_PURPOSES), "unknown page purpose")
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
    if version == 2:
        errors += [e for e in complete_pack_errors(m, layout, main) if e not in errors]
    else:
        # An old manifest is read as what it is. Fields of the new contract in it mean someone began a
        # migration by hand: say so, rather than read half of each contract.
        check(not legacy_only_fields(m), "complete-pack fields in a legacy manifest: declare schemaVersion 2; nothing is converted silently")
    # The vocabulary plan is evidence for a person's review, not a page map: its faults are reported under VOC-01.
    errors += vocabulary_plan_errors(m)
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
    for level in tiers(m):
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
    # The basic rules of every manifest, each by its own message: none of them may be lost while the contract grows.
    def menu(x, kinds):
        x["printSegments"][0]["pages"] += [{"kind": k} for k in kinds]
        x["files"][0]["pages"] += len(kinds)
    for change, message in (
            (lambda x: x.update(policyVersion="0.9"), "policy version"),
            (lambda x: x.update(policyCommit="main"), "policy commit SHA"),
            (lambda x: x["levels"].pop("C"), "level keys"),
            (lambda x: x["levels"]["AB"]["vocabularyPages"].append([]), "AB: vocabulary page count"),
            (lambda x: x["levels"]["AB"]["vocabularyPages"][0].pop(), "AB: vocabulary page mapping"),
            (lambda x: [h.update(purpose="the same") for h in x["levels"]["AB"]["homework"]], "AB: homework purposes"),
            (lambda x: x["levels"]["AB"]["tasks"][0].update(purpose=" "), "AB: task declarations"),
            (lambda x: x["levels"]["AB"]["tasks"][0].update(page="3"), "AB: task declarations"),
            (lambda x: x.update(files=[]), "no files"),
            (lambda x: x["files"].append(dict(x["files"][0])), "duplicate files"),
            (lambda x: x["files"][0].update(sha256="abc"), "file hash declaration"),
            (lambda x: x["files"][0].update(pages=0), "file page count"),
            (lambda x: x.update(printSegments=[]), "print segments missing"),
            (lambda x: x["printSegments"][0].update(file=name.replace("Test", "Missing")), "invalid print segment"),
            (lambda x: x["printSegments"][0]["pages"][2].update(kind="poster"), "unknown page kind"),
            (lambda x: menu(x, ["menu-front", "blank"]), "menu pairing"),
            (lambda x: menu(x, ["blank", "menu-back"]), "orphan menu back"),
            (lambda x: x.update(extraAssets={}), "extraAssets must be a list")):
        c = copy.deepcopy(m)
        change(c)
        assert message in validate(c), (message, validate(c))
    assert (lambda c: menu(c, ["menu-front", "menu-back"]) or not validate(c))(copy.deepcopy(m)), "a menu pair on facing sides is valid"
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

    # ---- the complete pack (schemaVersion 2): one PDF, teacher guide first, a student segment and an answer key per level ----
    assert schema(m) == 1 and schema({"schemaVersion": 2}) == 2 and schema({"schemaVersion": 3}) is None and schema({"schemaVersion": True}) is None
    assert "cannot certify a complete-pack export" in contract(m)
    legacy = copy.deepcopy(m)
    legacy["schemaVersion"] = 1
    assert not validate(legacy), validate(legacy)
    mixed = "complete-pack fields in a legacy manifest: declare schemaVersion 2; nothing is converted silently"
    for change, message in ((lambda x: x.update(pack={"id": "PK-1"}), mixed), (lambda x: x.update(spreads=[]), mixed),
                            (lambda x: x["printSegments"][0].update(section="student"), mixed),
                            # a migration begun by hand shows in any field of the new contract, not only in the three above
                            *[(lambda x, k=k: x["printSegments"][0].update({k: "x"}), mixed) for k in PACK["fieldsRefusedInLegacy"]["segment"]],
                            *[(lambda x, k=k: x["levels"]["AB"].update({k: "x"}), mixed) for k in PACK["fieldsRefusedInLegacy"]["level"]],
                            *[(lambda x, k=k: x["levels"]["DE"]["tasks"][-1].update({k: "x"}), mixed) for k in PACK["fieldsRefusedInLegacy"]["task"]],
                            *[(lambda x, k=k: x["levels"]["C"]["coreWords"][-1].update({k: "x"}), mixed) for k in PACK["fieldsRefusedInLegacy"]["coreWord"]],
                            (lambda x: x["printSegments"][0]["pages"][2].update(purpose="answer-key"), "unknown page purpose"),
                            (lambda x: x.update(schemaVersion=3), "schemaVersion: 1 (legacy split pack, also when absent) or 2 (complete pack)"),
                            (lambda x: x["files"][0].update(name="2026_12_W03_Test_Complete_Pack_Revised.pdf"), "filename")):
        c = copy.deepcopy(m)
        change(c)
        assert message in validate(c), (message, validate(c))

    cname = "2026_12_W03_Test_Complete_Pack_Revised.pdf"

    def complete(key_at_end=False):
        segs, levels = [], {}

        def seg(sid, section, pages, **more):
            first = sum(len(x["pages"]) for x in segs) + 1
            segs.append({"id": sid, "file": cname, "section": section, "bookmark": sid, "orientation": "portrait", "duplex": "long-edge",
                         "range": [first, first + len(pages) - 1], "pages": pages, **more})

        seg("guide", "teacher-guide", [{"kind": "normal", "purpose": "teacher-guide"} for _ in range(2)])
        for k, r in RULES["levels"].items():
            start = sum(len(x["pages"]) for x in segs)
            seg("student-" + k, "student", [{"kind": "normal"} for _ in range(6)], level=k)
            if not key_at_end:
                seg("key-" + k, "answer-key", [{"kind": "normal", "purpose": "answer-key"}], level=k)
            words = ["word" + str(i) for i in range(r["coreWords"])]
            per = r.get("wordsPerVocabularyPage", len(words))
            levels[k] = {"moduleId": "MOD-" + k, "coreWords": [{"word": w, "asset": "synthetic-" + w, "assetId": "AS-" + w} for w in words],
                         "vocabularyPages": [words[i:i + per] for i in range(0, len(words), per)],
                         "homework": [{"page": start + 3 + i, "purpose": str(i)} for i in range(4)],
                         "tasks": [{"id": f"IT-{k}-{i}", "page": start + 3 + i, "type": f, "family": f, "purpose": str(i),
                                    "languageTarget": "names the taught words", "cognitiveOperation": "recall"} for i, f in enumerate(fams)]}
        seg("activity", "activity", [{"kind": "cutout", "purpose": "activity"}, {"kind": "blank"}])
        if key_at_end:
            seg("keys", "answer-key", [{"kind": "normal", "purpose": "answer-key", "level": k} for k in levels], levels=list(levels))
        return {"schemaVersion": 2, "policyVersion": RULES["version"], "policyCommit": "a" * 40, "topic": "Test", "levels": levels,
                "variety": {"previousPacks": ["2026_11_W04_One", "2026_12_W01_Two"]},
                "pack": {"id": "PK-2026-12-W03-test", "edition": {"id": "ED-teaching", "kind": "teaching", "version": "1"}, "dependency": "BOOK_DEPENDENT",
                         "rights": {k: "unknown" for k in PACK["rightsScopes"]}, "lifecycle": {"status": "Revised"}},
                "files": [{"name": cname, "sha256": "b" * 64, "pages": sum(len(x["pages"]) for x in segs)}], "printSegments": segs,
                "spreads": [{"segment": "student-AB", "left": 2, "right": 3, "purpose": "reference beside practice"}],
                "reviews": {x: {"status": "PASS", "evidence": "synthetic fixture only"} for x in RULES["requiredReviewIds"]}}

    cp = complete()
    assert not validate(cp), validate(cp)
    assert "candidate contract" in contract(cp) and not pack_flags(cp) and not pack_flags(m)

    # ---- the recorded vocabulary plan (Core §4.1): the record is checked, never the difficulty ----------------
    assert set(PLAN["calibrationReviewIds"]) <= set(RULES["requiredReviewIds"]) and set(PLAN["optionalRoles"]) <= set(PLAN["roles"])
    assert all(set(PLAN["planningMix"][k]) == set(PLAN["roles"]) and sum(PLAN["planningMix"][k].values()) == r["coreWords"] for k, r in RULES["levels"].items()), \
        "the planning mix of each level fills exactly its study slots"

    def planned(x, source="book"):
        """A copy of x with a complete plan in the planning-default mix; the first target of each level was taught before."""
        x = copy.deepcopy(x)
        levels = {}
        for k in RULES["levels"]:
            words = [w["word"] for w in x["levels"][k]["coreWords"]]
            roles = [r for r in PLAN["roles"] for _ in range(PLAN["planningMix"][k][r])]
            levels[k] = {"targets": [{"id": w + ".n.01", "word": w, "lemma": w, "sense": "synthetic sense of " + w, "pos": "noun", "instructionalRole": r, "provenance": source,
                                      **({"sourceLocation": "synthetic p. 1"} if source == "book" else {}), "difficultyRationale": "synthetic",
                                      "expectedOutcome": "recall" if r == "core" else "recognition", "spellingRequired": r == "core",
                                      "assessmentEligible": r not in PLAN["optionalRoles"],
                                      **({"status": "review", "reviewHistory": [{"pack": "2026_NOV_04_One"}]} if i == 0 else {"status": "new"})}
                                     for i, (w, r) in enumerate(zip(words, roles))]}
        x["vocabularyPlan"] = {"version": "1", "comparedPacks": ["2026_NOV_04_One", "2026_DEC_01_Two"], "levels": levels}
        return x

    assert pack_period(m) == pack_period(cp) == (2026, 12, 3) and pack_period({}) is None and pack_period({"files": "x"}) is None and pack_period({"files": [{"name": "notes.pdf"}]}) is None
    for base in (m, cp):
        assert not validate(base) and not plan_required(base) and not vocabulary_flags(base), "a pack dated before the plan is owed may leave it out"
        assert not validate(planned(base)) and not vocabulary_flags(planned(base)), (validate(planned(base)), vocabulary_flags(planned(base)))
    aim = lambda x, k="AB", i=1: x["vocabularyPlan"]["levels"][k]["targets"][i]
    more = lambda x, **fields: x["vocabularyPlan"]["levels"]["AB"]["targets"].append(dict(aim(x), **fields))
    VP = "VOC-01: vocabulary plan: "
    history = VP + "AB: a review target names the earlier packs in reviewHistory; a new target, or one with unknown history, has none"
    optional = VP + "DE: a Challenge target is optional: not assessment-eligible, no required spelling"
    source = VP + "AB: provenance, and for a book word where it is in the book"
    for change, message in (
            (lambda x: x.update(vocabularyPlan=[]), VP + "must be an object with version, comparedPacks and levels"),
            (lambda x: x["vocabularyPlan"].pop("version"), VP + "version"),
            (lambda x: x["vocabularyPlan"].update(comparedPacks=["One", " one "]), VP + "name the earlier packs each level was compared with, or record in baselineNote why fewer exist"),
            (lambda x: x["vocabularyPlan"]["levels"].pop("C"), VP + "one entry per level"),
            (lambda x: x["vocabularyPlan"]["levels"]["AB"].update(targets={}), VP + "AB: targets"),
            (lambda x: x["vocabularyPlan"]["levels"]["AB"]["targets"].pop(), VP + "AB: every core word needs exactly one target"),
            (lambda x: more(x, id="twice.n.01"), VP + "AB: every core word needs exactly one target"),
            (lambda x: more(x, id="extra.n.01", word="unlisted", lemma="unlisted"), VP + "AB: a target that is not a core word must be one of the level's extensionWords, once"),
            (lambda x: aim(x).update(id="has space"), VP + "AB: every target needs its own stable id"),
            (lambda x: aim(x).update(id=aim(x, i=0)["id"]), VP + "AB: every target needs its own stable id"),
            (lambda x: aim(x).update(lemma=aim(x, i=0)["lemma"].upper(), sense=" " + aim(x, i=0)["sense"]), VP + "AB: two targets carry the same lemma and sense"),
            (lambda x: aim(x).update(pos="thing"), VP + "AB: lemma, sense and part of speech"),
            (lambda x: aim(x).update(sense=" "), VP + "AB: lemma, sense and part of speech"),
            (lambda x: aim(x).update(instructionalRole="Core"), VP + "AB: instructional role"),
            (lambda x: aim(x).pop("sourceLocation"), source),
            (lambda x: aim(x).update(provenance="internet"), source),
            (lambda x: aim(x).update(difficultyRationale=""), VP + "AB: difficulty rationale"),
            (lambda x: aim(x).update(expectedOutcome="mastery"), VP + "AB: expected outcome"),
            (lambda x: aim(x).update(assessmentEligible="yes"), VP + "AB: spellingRequired and assessmentEligible are true or false"),
            (lambda x: aim(x).update(status="review"), history),                                # taught before, but where?
            (lambda x: aim(x).update(reviewHistory=[{"pack": "2026_NOV_04_One"}]), history),    # new, yet with a history
            (lambda x: aim(x, i=0).update(reviewHistory=[{"pack": " "}]), history),
            (lambda x: aim(x).update(status="known"), history),
            (lambda x: aim(x, "DE", -1).update(assessmentEligible=True), optional),
            (lambda x: aim(x, "DE", -1).update(spellingRequired=True), optional),
            (lambda x: aim(x, "C", 0).update(sense="another sense"), VP + "target id word0.n.01 stands for another lemma, sense or part of speech in another level"),
            (lambda x: x["vocabularyPlan"]["levels"]["AB"].update(mixReason=""), VP + "AB: mixReason and sourceException are sentences when recorded")):
        for base in (m, cp):
            p = planned(base)
            change(p)
            assert message in validate(p), (message, validate(p))
            assert not vocabulary_flags(p), "a faulty plan is reported as faulty; nothing is flagged on top of it"
            assert all(re.match(r"[A-Z]+-\d+: ", e) for e in validate(p)), "a plan fault is a review fault: the files can still be measured"
    p = planned(m)                              # a supplemental word outside the study slots: allowed once it is an extension word, and not part of the mix
    p["levels"]["AB"]["extensionWords"] = ["Bonus"]
    more(p, id="bonus.n.01", word="bonus", lemma="bonus", sense="synthetic sense of bonus", instructionalRole="challenge", spellingRequired=False, assessmentEligible=False)
    assert not validate(p) and not vocabulary_flags(p), (validate(p), vocabulary_flags(p))
    p = planned(m)                              # no comparable history yet: said in words, not invented
    p["vocabularyPlan"].update(comparedPacks=[], baselineNote="the first packs of a new group")
    assert not validate(p), validate(p)
    # From the week the owner set, a pack owes the plan; the name of the worksheet file says which week it is.
    missing = VP[:-2] + " missing: packs from 2026-12 W04 on record it (Core §4.1); without it VOC-01, VOC-03, LVL-01 are NOT CHECKED, not PASS"
    for base, old, stamps in ((m, "2026_DEC_03", (("2026_NOV_05", False), ("2026_DEC_03", False), ("2026_DEC_04", True), ("2026_DEC_06", True), ("2027_JAN_01", True))),
                              (cp, "2026_12_W03", (("2026_11_W05", False), ("2026_12_W03", False), ("2026_12_W04", True), ("2027_01_W01", True)))):
        for stamp, owed in stamps:
            x = copy.deepcopy(base)
            x["files"][0]["name"] = x["files"][0]["name"].replace(old, stamp)
            for s in x["printSegments"]:
                s["file"] = x["files"][0]["name"]
            assert plan_required(x) is owed and validate(x) == ([missing] if owed else []), (stamp, validate(x))
            assert not validate(planned(x)), (stamp, validate(planned(x)))

    def raised(x):
        return {(code, level): message for code, level, message in vocabulary_flags(x)}

    # The mix is a planning default: another mix is shown to a person with its reason, and never fails.
    p = planned(m)
    aim(p).update(instructionalRole="topic", spellingRequired=False)
    r = raised(p)
    assert not validate(p) and set(r) == {("VOC-01/mix-differs-from-planning-default", "AB")}, (validate(p), r)
    assert "Core 3 / Topic 3 / Challenge 0" in r["VOC-01/mix-differs-from-planning-default", "AB"] and "no reason is recorded" in r["VOC-01/mix-differs-from-planning-default", "AB"]
    p["vocabularyPlan"]["levels"]["AB"]["mixReason"] = "the source has few high-utility words"
    assert "reason in the plan: the source has few" in raised(p)["VOC-01/mix-differs-from-planning-default", "AB"] and not validate(p)
    # A study slot filled from outside the book is an exception the owner approves, except where there is no book.
    p = planned(m, source="topic")
    r = raised(p)
    assert not validate(p) and set(r) == {("VOC-01/study-slot-not-from-book", k) for k in RULES["levels"]} and "no owner-approved exception" in r["VOC-01/study-slot-not-from-book", "C"], r
    p["vocabularyPlan"]["levels"]["C"]["sourceException"] = "owner approved on a synthetic date"
    assert "exception in the plan: owner approved" in raised(p)["VOC-01/study-slot-not-from-book", "C"]
    p = planned(cp, source="topic")
    assert set(raised(p)) == {("VOC-01/study-slot-not-from-book", k) for k in RULES["levels"]}
    p["pack"]["dependency"] = "STANDALONE"
    assert not validate(p) and not raised(p), raised(p)
    p = planned(m)
    aim(p, "AB", -1).update(spellingRequired=True)          # the last A/B study slot is a Topic word in the default mix
    assert not validate(p) and set(raised(p)) == {("VOC-03/topic-spelling-required", "AB")}, raised(p)
    assert vocabulary_flags({}) == [] and vocabulary_flags({"vocabularyPlan": []}) == [] and vocabulary_flags(None) == []
    end = complete(key_at_end=True)             # all answer keys after the activity pack: valid, and handed to a person
    assert not validate(end), validate(end)
    assert [f[0] for f in pack_flags(end)] == ["PDF-02/answer-key-placement"], pack_flags(end)
    whose = "answer key: in a segment shared by levels, every key page names its level"
    for change, wrong in ((lambda x: x["printSegments"][-1]["pages"][0].pop("level"), whose),                       # whose key is this page?
                          (lambda x: x["printSegments"][-1]["pages"][0].update(level="ZZ"), "answer key: a page is marked for a level its segment does not cover"),
                          (lambda x: x["printSegments"][-1]["pages"].__setitem__(0, {"kind": "normal", "purpose": "answer-key", "levels": ["AB", "C"]}), None),   # one page, two keys
                          (lambda x: (x["printSegments"][-1]["pages"].append({"kind": "blank"}), x["printSegments"][-1].update(range=[x["printSegments"][-1]["range"][0], x["printSegments"][-1]["range"][1] + 1]),
                                      x["files"][0].update(pages=x["files"][0]["pages"] + 1)), None)):                # a blank back names no level
        c = complete(key_at_end=True)
        change(c)
        assert (wrong in validate(c)) if wrong else not validate(c), (wrong, validate(c))
    assert asset_file("art/./x.png") == asset_file("art/x.png") == asset_file(" art\\sub\\..\\x.png ") and asset_file(None) is None and asset_file("") == ""
    seg_of = lambda x, sid: next(g for g in x["printSegments"] if g["id"] == sid)
    task = lambda x: x["levels"]["AB"]["tasks"][0]

    def rename(x, new):                         # the file and every segment that points at it
        x["files"][0]["name"] = new
        for g in x["printSegments"]:
            g["file"] = new

    coupled = "a language level is not a grade or an age: record age and grade suitability per task, with evidence"
    order = "complete pack order: one student segment per level, in the order " + ", ".join(RULES["levels"])
    facing = "facing pair: left is an even local page and right the next page of the same print segment, neither blank, with its purpose"
    for change in (lambda x: task(x).update(age="unknown", gradeSuitability="unknown"),                 # not assessed is a valid answer
                   lambda x: task(x).update(age={"min": 7, "max": 9, "evidence": "synthetic observation"}),
                   lambda x: task(x).update(gradeSuitability=[{"jurisdiction": "KR", "grades": "1-2", "evidence": "synthetic review"}]),
                   # simple English with demanding thinking, and the reverse: the two are recorded apart, so both are valid
                   lambda x: task(x).update(languageTarget="single words with picture support", cognitiveOperation="compare two causes and justify a choice"),
                   lambda x: task(x).update(languageTarget="extended argument with counterpoints", cognitiveOperation="recall", prerequisites=["knows what floating is"]),
                   lambda x: seg_of(x, "guide")["pages"].__setitem__(1, {"kind": "blank"}),            # a blank back of a teacher segment names no purpose
                   lambda x: seg_of(x, "key-C")["pages"].__setitem__(0, {"kind": "blank", "purpose": "answer-key"}),   # or the purpose of its section
                   lambda x: seg_of(x, "key-C")["pages"][0].update(level="C"),                         # a key page may say whose key it is
                   lambda x: (seg_of(x, "activity")["pages"].__setitem__(slice(0, 2), [{"kind": "menu-front", "purpose": "activity"}, {"kind": "menu-back", "purpose": "activity"}]),
                              seg_of(x, "activity").update(duplex="short-edge")),                      # a menu, printed on both sides
                   lambda x: seg_of(x, "activity").update(duplex="simplex"),                           # cards with a blank back may be one-sided
                   lambda x: [d["coreWords"][1].update(asset="art/../synthetic-word1") for d in x["levels"].values()],   # another spelling of the word's own file
                   lambda x: x.pop("spreads")):
        c = complete()
        change(c)
        assert not validate(c), validate(c)
    for change, message in (
            (lambda x: x.update(schemaVersion=3), "schemaVersion: 1 (legacy split pack, also when absent) or 2 (complete pack)"),
            (lambda x: rename(x, cname.replace("_12_", "_13_")), "filename"),
            (lambda x: rename(x, cname.replace("_12_", "_00_")), "filename"),
            (lambda x: rename(x, cname.replace("W03", "W06")), "filename"),
            (lambda x: rename(x, cname.replace("W03", "03")), "filename"),
            (lambda x: rename(x, cname.replace("Revised", "Final")), "filename"),
            (lambda x: rename(x, cname.replace("_Revised", "")), "filename"),
            (lambda x: rename(x, cname.replace("_Revised", "_Revised_Verified")), "filename"),            # exactly one lifecycle suffix
            (lambda x: rename(x, cname.replace("_12_", "_DEC_")), "filename"),                          # the month is a number
            (lambda x: rename(x, cname.replace("Test", "Tést")), "filename"),                           # ASCII topic
            (lambda x: rename(x, cname.replace("Revised", "Draft")), "lifecycle: the file name carries another status than pack.lifecycle.status"),
            (lambda x: rename(x, name), "filename"),                                    # a split-pack name on a complete pack
            (lambda x: x["files"].append({"name": cname.replace("Test", "Other"), "sha256": "c" * 64, "pages": 1}), "complete pack: exactly one PDF"),
            (lambda x: x["pack"]["lifecycle"].update(status="Draft"), "lifecycle: the file name carries another status than pack.lifecycle.status"),
            (lambda x: x["pack"]["lifecycle"].update(status="Final"), "lifecycle status"),
            (lambda x: x["pack"].pop("id"), "pack id: a stable ASCII id is required"),
            (lambda x: x["pack"].update(id="pack 1"), "pack id: a stable ASCII id is required"),
            (lambda x: x.pop("pack"), "pack id: a stable ASCII id is required"),
            (lambda x: x["pack"]["edition"].update(kind="pirate"), "edition: id, kind and version"),
            (lambda x: x["pack"]["edition"].pop("version"), "edition: id, kind and version"),
            (lambda x: x["pack"].update(dependency="FREE"), "dependency status"),
            (lambda x: x["pack"]["rights"].pop("digital"), "rights: one status per scope; unknown is a status, cleared is a claim"),
            (lambda x: x["pack"]["rights"].update(digital="probably fine"), "rights: one status per scope; unknown is a status, cleared is a claim"),
            (lambda x: seg_of(x, "key-C").update(id="student-C"), "print segment IDs: every segment needs its own stable id"),
            (lambda x: seg_of(x, "key-C").pop("id"), "print segment IDs: every segment needs its own stable id"),
            (lambda x: seg_of(x, "student-C").update(range=[1, 6]), "print segment range is stale: it differs from the pages the segment lists"),
            (lambda x: seg_of(x, "student-C").pop("range"), "print segment range is stale: it differs from the pages the segment lists"),
            (lambda x: seg_of(x, "student-C").update(bookmark=" "), "bookmark: every print segment names its PDF bookmark"),
            (lambda x: seg_of(x, "student-C").update(orientation="sideways"), "print segment orientation"),
            (lambda x: seg_of(x, "student-C").update(duplex="booklet"), "print segment duplex mode"),
            (lambda x: seg_of(x, "student-C")["pages"][1].update(orientation="landscape"), "mixed orientation in one print segment"),
            (lambda x: seg_of(x, "student-C").update(section="parent-note"), "unknown section: a complete pack holds teacher-guide, student, answer-key and activity segments only"),
            (lambda x: seg_of(x, "student-C")["pages"][5].update(purpose="answer-key"), "teacher-only page inside a student print range"),
            (lambda x: seg_of(x, "activity")["pages"][0].update(purpose="teacher-guide"), "teacher-only page inside a student print range"),
            (lambda x: seg_of(x, "key-C")["pages"][0].update(purpose="classwork"), "teacher segment: every page carries the purpose of its section"),
            # a blank page of a teacher segment that claims a student purpose would be counted as a learning page with nothing to measure
            (lambda x: seg_of(x, "key-C")["pages"].__setitem__(0, {"kind": "blank", "purpose": "vocabulary", "level": "C"}), "teacher segment: every page carries the purpose of its section"),
            (lambda x: seg_of(x, "guide")["pages"].__setitem__(1, {"kind": "blank", "purpose": "classwork"}), "teacher segment: every page carries the purpose of its section"),
            (lambda x: seg_of(x, "key-C")["pages"][0].update(level="AB"), "answer key: a page is marked for a level its segment does not cover"),
            (lambda x: seg_of(x, "key-C")["pages"][0].update(levels=["C", "DE"]), "answer key: a page is marked for a level its segment does not cover"),
            (lambda x: (seg_of(x, "activity")["pages"].__setitem__(slice(0, 2), [{"kind": "menu-front", "purpose": "activity"}, {"kind": "menu-back", "purpose": "activity"}]),
                        seg_of(x, "activity").update(duplex="simplex")), "menu: its outside and inside are the two sides of one sheet, so its print segment cannot be simplex"),
            # one picture file under two asset IDs, spelled two ways
            (lambda x: [d["coreWords"][1].update(asset="art/../synthetic-word0") for d in x["levels"].values()], "asset IDs: every core-word illustration needs a stable assetId, one per file"),
            (lambda x: [d["coreWords"][1].update(asset="./synthetic-word0") for d in x["levels"].values()], "asset IDs: every core-word illustration needs a stable assetId, one per file"),
            (lambda x: seg_of(x, "student-C")["pages"][1].update(level="AB"), "student segment: a page is marked for another level than its segment"),
            (lambda x: seg_of(x, "student-C").pop("level"), "print segment level: a student or answer-key segment names its level"),
            (lambda x: seg_of(x, "activity").update(level="AB"), "print segment level: the teacher guide and the activity pack belong to no single level"),
            (lambda x: x["printSegments"].pop(0), "complete pack order: one General Teacher Guide, first"),
            (lambda x: x["printSegments"].append(x["printSegments"].pop(0)), "complete pack order: one General Teacher Guide, first"),
            (lambda x: x["printSegments"].insert(1, {**copy.deepcopy(x["printSegments"][0]), "id": "guide-2"}), "complete pack order: one General Teacher Guide, first"),
            (lambda x: x["printSegments"].insert(1, x["printSegments"].pop(3)), order),                 # C before AB
            (lambda x: x["printSegments"].remove(seg_of(x, "student-DE")), order),
            (lambda x: x["printSegments"].remove(seg_of(x, "key-DE")), "answer key: every level has exactly one teacher-only answer key segment"),
            (lambda x: x["printSegments"].append({**copy.deepcopy(seg_of(x, "key-DE")), "id": "key-DE-2"}), "answer key: every level has exactly one teacher-only answer key segment"),
            (lambda x: x["printSegments"].insert(1, x["printSegments"].pop(2)), "answer key: it comes after the student segment of its level"),
            (lambda x: x["printSegments"].insert(1, x["printSegments"].pop()), "complete pack order: the shared activity pack comes after the student segments"),
            (lambda x: x["levels"]["AB"]["homework"][0].update(page=seg_of(x, "key-AB")["range"][0]), "teacher-only page counted as a student learning page"),
            (lambda x: x["levels"]["AB"]["homework"][0].update(page=seg_of(x, "key-AB")["range"][0]), "AB: homework page is not a content page of the worksheet file"),
            (lambda x: task(x).update(page=1), "teacher-only page counted as a student learning page"),     # a page of the teacher guide
            (lambda x: task(x).update(page=seg_of(x, "student-C")["range"][0]), "AB: task page is not marked for this level"),
            (lambda x: x["levels"]["AB"]["homework"][0].update(page=seg_of(x, "student-DE")["range"][1]), "AB: homework page is not marked for this level"),
            (lambda x: task(x).update(id=x["levels"]["C"]["tasks"][0]["id"]), "item IDs: every task needs its own stable id"),
            (lambda x: task(x).pop("id"), "item IDs: every task needs its own stable id"),
            (lambda x: task(x).update(id=7), "item IDs: every task needs its own stable id"),
            (lambda x: x["levels"]["C"].pop("moduleId"), "module IDs: every level needs its own stable moduleId"),
            (lambda x: x["levels"]["C"].update(moduleId="MOD-AB"), "module IDs: every level needs its own stable moduleId"),
            (lambda x: x["levels"]["C"]["coreWords"][0].pop("assetId"), "asset IDs: every core-word illustration needs a stable assetId, one per file"),
            (lambda x: x["levels"]["C"]["coreWords"][0].update(assetId="AS-word1"), "asset IDs: every core-word illustration needs a stable assetId, one per file"),
            (lambda x: x["levels"]["C"]["coreWords"][0].update(assetId="AS-other"), "asset IDs: every core-word illustration needs a stable assetId, one per file"),
            (lambda x: x["levels"]["AB"].update(grade="Grade 1"), coupled),
            (lambda x: x["levels"]["DE"].update(cefr="B1"), coupled),
            (lambda x: x["levels"]["AB"].update(age={"min": 5, "max": 7}), coupled),
            (lambda x: task(x).update(cefr="A1"), coupled),
            (lambda x: task(x).update(gradeEquivalent="2"), coupled),
            (lambda x: task(x).pop("cognitiveOperation"), "AB: learning targets: every task records its language target and its cognitive operation, separately"),
            (lambda x: task(x).update(languageTarget=" "), "AB: learning targets: every task records its language target and its cognitive operation, separately"),
            (lambda x: task(x).update(prerequisites="knows numbers"), "AB: conceptual prerequisites are a list of statements"),
            (lambda x: task(x).update(age={"min": 9, "max": 7, "evidence": "e"}), "AB: age suitability is unknown, or a range of whole years with its evidence"),
            (lambda x: task(x).update(age={"min": 7, "max": 9}), "AB: age suitability is unknown, or a range of whole years with its evidence"),
            (lambda x: task(x).update(age="about 8"), "AB: age suitability is unknown, or a range of whole years with its evidence"),
            (lambda x: task(x).update(gradeSuitability=[{"grades": "1-2", "evidence": "e"}]), "AB: grade suitability is unknown, or names a jurisdiction, the grades and the evidence"),
            (lambda x: task(x).update(gradeSuitability=[{"jurisdiction": "KR", "grades": "1-2"}]), "AB: grade suitability is unknown, or names a jurisdiction, the grades and the evidence"),
            (lambda x: task(x).update(gradeSuitability="Grade 2"), "AB: grade suitability is unknown, or names a jurisdiction, the grades and the evidence"),
            (lambda x: x["spreads"][0].update(left=3, right=4), facing),                                # 3 is a right-hand page: 3-4 are front and back
            (lambda x: x["spreads"][0].update(left=1, right=2), facing),
            (lambda x: x["spreads"][0].update(right=4), facing),
            (lambda x: x["spreads"][0].update(left=6, right=7), facing),                                # past the end of the segment
            (lambda x: x["spreads"][0].update(segment="student-ZZ"), facing),
            (lambda x: x["spreads"][0].pop("purpose"), facing),
            (lambda x: x["spreads"][0].update(segment="activity", left=2, right=3), facing),
            (lambda x: x.update(spreads={"left": 2}), "spreads must be a list"),
            (lambda x: x["reviews"]["IMG-01"].update(status="NOT CHECKED"), "IMG-01: status"),          # the rules of the split pack still apply
            (lambda x: x["levels"]["AB"]["coreWords"].pop(), "AB: core words"),
            (lambda x: x["levels"]["C"]["homework"].pop(), "C: homework pages"),
            (lambda x: seg_of(x, "activity")["pages"].pop(), "cutout requires recto and blank back")):
        c = complete()
        change(c)
        assert message in validate(c), (message, validate(c))

    # A lifecycle status is a claim about evidence. While the template is only proposed nothing can be Verified.
    def promoted(status, **more):
        c = complete()
        c["files"][0]["name"] = cname.replace("Revised", status)
        c["printSegments"] = [{**g, "file": c["files"][0]["name"]} for g in c["printSegments"]]
        c["pack"]["lifecycle"] = {"status": status, "evidence": {"educationalReview": "synthetic", "technicalCheck": "synthetic", "artifactSha256": "b" * 64,
                                                                    "rightsClearance": "synthetic", "distributionConditions": "synthetic"}}
        c["pack"].update(more)
        return c
    kept = RULES["templateTokens"]
    try:
        for status in PACK["verifiedStatuses"]:
            RULES["templateTokens"] = {"status": "proposed"}
            assert f"lifecycle: {status} needs the measured template; the style tokens are only proposed" in validate(promoted(status))
        RULES["templateTokens"] = {"status": "measured", "tokens": [{"role": "body", "font": "F", "size": 14, "color": "#000000"}]}
        assert not validate(promoted("Verified")), validate(promoted("Verified"))
        c = promoted("Verified")
        c["pack"]["lifecycle"]["evidence"].pop("technicalCheck")
        assert "lifecycle: Verified needs recorded evidence: " + ", ".join(PACK["verifiedEvidence"]) in validate(c), validate(c)
        c = promoted("Verified")
        c["pack"]["lifecycle"]["evidence"]["artifactSha256"] = "c" * 64             # the evidence was written for another export
        assert "lifecycle: the evidence names another file than the one in this manifest" in validate(c), validate(c)
        c = promoted("Verified")
        c["pack"]["lifecycle"].pop("evidence")
        assert "lifecycle: Verified needs recorded evidence: " + ", ".join(PACK["verifiedEvidence"]) in validate(c), validate(c)
        rights = "lifecycle: Publication_Ready needs cleared rights for its distribution scope"
        assert rights in validate(promoted("Publication_Ready")), "no distribution scope"
        assert rights in validate(promoted("Publication_Ready", distributionScope="commercial")), "rights unknown"
        cleared = {**{k: "unknown" for k in PACK["rightsScopes"]}, "commercial": "cleared"}
        assert rights in validate(promoted("Publication_Ready", distributionScope="freePublic", rights=cleared)), "cleared for another scope"
        assert not validate(promoted("Publication_Ready", distributionScope="commercial", rights=cleared)), validate(promoted("Publication_Ready", distributionScope="commercial", rights=cleared))
        c = promoted("Publication_Ready", distributionScope="commercial", rights=cleared)
        c["pack"]["lifecycle"]["evidence"].pop("rightsClearance")
        assert "lifecycle: Publication_Ready needs recorded evidence: " + ", ".join(PACK["publicationEvidence"]) in validate(c), validate(c)
    finally:
        RULES["templateTokens"] = kept
    assert set(PACK["proposedPublicAliases"]) == {"status", *RULES["levels"]} and PACK["proposedPublicAliases"]["status"] == "proposed", "public names are proposals, one per production tier"
    assert set(PACK["verifiedStatuses"]) < set(PACK["lifecycleStatuses"]) and PACK["answerKeyPlacement"] == "after-level"
    for good in ("2026_01_W01_A_Complete_Pack_Draft.pdf", "2026_12_W05_At_the_Restaurant_Complete_Pack_Publication_Ready.pdf", "2026_09_W02_Float_or_Sink_Complete_Pack_Under_Review.pdf"):
        assert re.fullmatch(PACK["filenamePattern"], good), good
    for bad in ("2026_DEC_W03_Test_Complete_Pack_Draft.pdf", "2026_12_W00_Test_Complete_Pack_Draft.pdf", "2026_12_W3_Test_Complete_Pack_Draft.pdf", "2026_12_W03_Complete_Pack_Draft.pdf",
                "2026_12_W03_Test_Complete_Pack_draft.pdf", "2026_12_W03_Test_Complete_Pack_Draft_Verified.pdf", "2026_12_W03_Tést_Complete_Pack_Draft.pdf", "26_12_W03_Test_Complete_Pack_Draft.pdf",
                "2026_12_W03_Test_Complete_Pack_Draft (1).pdf"):
        assert not re.fullmatch(PACK["filenamePattern"], bad), bad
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
    # ---- level schemes (Core §4.3): A to F is its own scheme; a legacy pack is never read as one ----------------
    af_rules = SCHEMES["af-v1"]
    assert scheme_id(m) == scheme_id(cp) == LEGACY_SCHEME and scheme(m) is LEGACY and list(tiers(m)) == ["AB", "C", "DE"]
    assert scheme_id({"levelScheme": "af-v9"}) is None and scheme_id({"levelScheme": ["af-v1"]}) is None and scheme_id("x") == LEGACY_SCHEME
    assert [v["coreWords"] for v in af_rules["levels"].values()] == [4, 6, 8, 10, 10, 12] and af_rules["studentPages"] == 8 and af_rules["homeworkPages"] == 2 \
        and af_rules["pageExtension"]["levels"] == ["E", "F"]

    def six():
        """A synthetic A–F complete pack: eight instructional pages a level, two of them homework, activity material in three bands."""
        segs, levels = [], {}

        def seg(sid, section, pages, **more):
            first = sum(len(x["pages"]) for x in segs) + 1
            segs.append({"id": sid, "file": cname, "section": section, "bookmark": sid, "orientation": "portrait", "duplex": "long-edge",
                         "range": [first, first + len(pages) - 1], "pages": pages, **more})

        seg("guide", "teacher-guide", [{"kind": "normal", "purpose": "teacher-guide"} for _ in range(2)])
        for k, r in af_rules["levels"].items():
            start = sum(len(x["pages"]) for x in segs)
            seg("student-" + k, "student", [{"kind": "normal"} for _ in range(8)], level=k)
            seg("key-" + k, "answer-key", [{"kind": "normal", "purpose": "answer-key"}], level=k)
            words = ["word" + str(i) for i in range(r["coreWords"])]
            levels[k] = {"moduleId": "MOD-" + k, "coreWords": [{"word": w, "asset": "synthetic-" + w, "assetId": "AS-" + w} for w in words],
                         "vocabularyPages": [words[:6], words[6:]] if len(words) > 10 else [words],
                         "homework": [{"page": start + 7 + i, "purpose": str(i)} for i in range(2)],
                         "tasks": [{"id": f"IT-{k}-{i}", "page": start + 3 + i, "type": f, "family": f, "purpose": str(i),
                                    "languageTarget": "names the taught words", "cognitiveOperation": "recall"} for i, f in enumerate(fams)]}
        for band in af_rules["activityBands"]:
            seg("activity-" + band, "activity", [{"kind": "cutout", "purpose": "activity"}, {"kind": "blank"}], band=band)
        return {**complete(), "levelScheme": "af-v1", "levels": levels, "printSegments": segs,
                "files": [{"name": cname, "sha256": "b" * 64, "pages": sum(len(x["pages"]) for x in segs)}],
                "spreads": [{"segment": "student-A", "left": 2, "right": 3, "purpose": "reference beside practice"}]}

    af = six()
    assert not validate(af) and list(tiers(af)) == list("ABCDEF") and not vocabulary_flags(af), validate(af)

    def af_bad(message, change, base=None):
        c = copy.deepcopy(af if base is None else base)
        change(c)
        assert message in validate(c), (message, validate(c))

    def student(c, k="A"):
        return next(s for s in c["printSegments"] if s["id"] == "student-" + k)

    af_bad("level keys", lambda c: c.pop("levelScheme"))                                    # six levels read against the legacy three
    af_bad("level scheme: unknown; a manifest names a scheme of worksheet-rules.json, or none for a legacy AB / C / DE pack", lambda c: c.update(levelScheme="af-v9"))
    af_bad("level keys", lambda c: c.update(levelScheme="af-v1"), base=cp)                  # a legacy pack is not renamed into an A–F pack
    af_bad("level scheme: af-v1 is recorded as a complete pack (schemaVersion 2); a legacy split pack keeps the legacy levels", lambda c: c.update(levelScheme="af-v1"), base=m)
    af_bad("A: core words", lambda c: (c["levels"]["A"]["coreWords"].pop(), c["levels"]["A"]["vocabularyPages"][0].pop()))
    # What the legacy scheme fixed carries over to the level it is compared with; a level without a counterpart is left open.
    # Owner decision 2026-12-30: A and B are picture cards as legacy A/B; from C on a list with the picture on the left, as legacy C and D/E.
    assert af_rules["vocabularyStudyLayout"] == {**dict.fromkeys("AB", RULES["vocabularyStudyLayout"]["AB"]), **dict.fromkeys("CD", RULES["vocabularyStudyLayout"]["C"]), **dict.fromkeys("EF", RULES["vocabularyStudyLayout"]["DE"])}
    assert set(af_rules["vocabularyStudyLayout"]) == set(af_rules["levels"])        # no level is left without a layout
    assert {k: af_rules["levels"]["F"][k] for k in ("vocabularyPages", "wordsPerVocabularyPage")} == {k: RULES["levels"]["DE"][k] for k in ("vocabularyPages", "wordsPerVocabularyPage")}
    assert not any("wordsPerVocabularyPage" in af_rules["levels"][k] or "vocabularyPages" in af_rules["levels"][k] for k in "ABCDE")
    af_bad("F: words per page", lambda c: c["levels"]["F"].update(vocabularyPages=[c["levels"]["F"]["vocabularyPages"][0] + c["levels"]["F"]["vocabularyPages"][1][:1], c["levels"]["F"]["vocabularyPages"][1][1:]]))
    af_bad("F: vocabulary page count", lambda c: c["levels"]["F"].update(vocabularyPages=[c["levels"]["F"]["vocabularyPages"][0] + c["levels"]["F"]["vocabularyPages"][1]]))
    af_bad("F: vocabulary page count", lambda c: c["levels"]["F"].update(vocabularyPages=[c["levels"]["F"]["vocabularyPages"][0][:4], c["levels"]["F"]["vocabularyPages"][0][4:], c["levels"]["F"]["vocabularyPages"][1]]))
    pages = "student segment: each level has exactly 8 instructional pages, blank backs not counted"
    af_bad(pages, lambda c: student(c)["pages"].pop())
    af_bad(pages, lambda c: student(c)["pages"].append({"kind": "normal"}))
    af_bad(pages, lambda c: student(c)["pages"][1].update(kind="blank"))                    # a blank back is not an instructional page
    # Levels E and F may grow when the reason and the use of every added page are recorded; A to D never do, and homework stays at two pages.
    def longer(k="F", more=2, uses=("reading", "writing"), **change):
        c = copy.deepcopy(af)
        seg, at = student(c, k), 0
        at = seg["range"][0] + 5
        seg["pages"][5:5] = [{"kind": "normal"} for _ in range(more)]
        moved = lambda n: n + more if n >= at else n
        for x in c["printSegments"]:
            x["range"] = [x["range"][0] if x is seg else moved(x["range"][0]), moved(x["range"][1])]
        for d in c["levels"].values():
            for row in [*d["homework"], *d["tasks"]]:
                row["page"] = moved(row["page"])
        c["files"][0]["pages"] += more
        c["levels"][k]["pageExtension"] = {"reason": "The longer text needs its own reading page and a planning page.",
                                           "addedPages": [{"page": at + i, "use": u} for i, u in enumerate(uses)], **change}
        return c

    assert not validate(longer()) and not validate(longer("E", 3, ("vocabulary", "reasoning", "reading"))), validate(longer())
    assert "page extension: only levels E, F may have more than 8 instructional pages" in validate(longer("C")), validate(longer("C"))
    assert "page extension: the pedagogical reason is recorded in a sentence" in validate(longer(reason="more practice"))
    each = "page extension: every page above the standard number is listed once with its use (vocabulary, reading, reasoning, writing); homework is not extended"
    assert each in validate(longer(uses=("reading",))) and each in validate(longer(uses=("reading", "homework"))) and each in validate(longer(addedPages=[]))
    silent = longer()
    silent["levels"]["F"].pop("pageExtension")
    assert pages in validate(silent), "ten pages without a record are refused"
    propped = longer()                          # a prop is not an instructional page, so it cannot stand in for an added one
    seg = next(s for s in propped["printSegments"] if s.get("level") == "F" and s["section"] == "student")
    seg["pages"][propped["levels"]["F"]["pageExtension"]["addedPages"][0]["page"] - seg["range"][0]] = {"kind": "cutout", "purpose": "activity"}
    assert each in validate(propped), validate(propped)
    af_bad("A: homework pages", lambda c: c["levels"]["A"]["homework"].append({"page": 5, "purpose": "third"}))
    af_bad("A: homework pages", lambda c: c["levels"]["A"]["homework"].pop())
    af_bad("B: homework purposes", lambda c: c["levels"]["B"]["homework"][1].update(purpose=c["levels"]["B"]["homework"][0]["purpose"]))
    band = "activity segment: it names its activity band (AB, CD, EF), or the bands that share it"
    af_bad(band, lambda c: c["printSegments"][-1].pop("band"))
    af_bad(band, lambda c: c["printSegments"][-1].update(band="DE"))
    af_bad(band, lambda c: c["printSegments"][-1].update(bands=["EF"]))                     # band and bands together
    af_bad("activity pack: activity material for each band: AB, CD, EF", lambda c: c["printSegments"][-1].update(band="AB"))
    # A band is met by activity material: a segment of blank pages does not meet it. The blank back of a real sheet stays allowed.
    af_bad("activity pack: activity material for each band: AB, CD, EF", lambda c: c["printSegments"][-1].update(pages=[{"kind": "blank"}, {"kind": "blank"}]))
    # A prop put inside a student range is not one of the eight instructional pages, whether it is a menu or a page of activity material.
    def prop(c, pages):
        seg, tasks = student(c), c["levels"]["A"]["tasks"]
        first = seg["range"][0]
        for i, p in pages.items():
            seg["pages"][i] = p
        taken = {first + i for i in pages}
        free = [first + i for i in range(len(seg["pages"])) if first + i not in taken and first + i not in {h["page"] for h in c["levels"]["A"]["homework"]}]
        for t in tasks:
            if t["page"] in taken:
                t["page"] = free[0]
    af_bad(pages, lambda c: prop(c, {2: {"kind": "menu-front"}, 3: {"kind": "menu-back"}}))
    af_bad(pages, lambda c: prop(c, {2: {"kind": "cutout", "purpose": "activity"}}))
    af_bad("activity band: only an activity segment names a band", lambda c: student(c).update(band="AB"))
    af_bad("activity band: this level scheme has no activity bands", lambda c: c["printSegments"][-1].update(band="AB"), base=cp)
    shared = copy.deepcopy(af)                  # one prop for every band, said so
    shared["printSegments"][-1].pop("band")
    shared["printSegments"][-1]["bands"] = ["EF", "AB"]
    assert not validate(shared), validate(shared)
    # History that was not verified is recorded as unknown: accepted without earlier packs, refused with them.
    unsure = planned(m)
    unsure["vocabularyPlan"]["levels"]["AB"]["targets"][1]["status"] = "unknown"
    assert not validate(unsure), validate(unsure)
    unsure["vocabularyPlan"]["levels"]["AB"]["targets"][1]["reviewHistory"] = [{"pack": "2026_NOV_04_One"}]
    assert any("unknown history" in e for e in validate(unsure)), validate(unsure)
    assert RULES["roleLabels"]["phrases"] and all(isinstance(x, str) and x.strip() == x and len(x.split()) >= 2 for x in RULES["roleLabels"]["phrases"]), \
        "a role label is a phrase of at least two words, so that an ordinary word such as “core” or “topic” is never refused"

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
            for code, where, message in family_flags(manifest) + pack_flags(manifest) + vocabulary_flags(manifest):
                print(f"REVIEW  {code}  {where}: {message}")
            print("CONTRACT  " + contract(manifest))
            print("STRUCTURAL MANIFEST PASS — independent artifact QA required")
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
        print("INVALID MANIFEST:", e)
        sys.exit(1)
