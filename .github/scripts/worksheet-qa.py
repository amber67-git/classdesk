"""Structural checks for the worksheet manifest, the activity registry and the policy documents.

Standard library only. This file never opens a PDF or an image: that is done by
worksheet-artifact-qa.py, which reuses the rules and the manifest checks defined here.

    python3 .github/scripts/worksheet-qa.py manifest.json        check one manifest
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
COLLECTIONS = {"detail": r"[A-Z]{2,4}-\d{2,}", "family": r"A\d{2,}", "ideas": r"I\d{2,}", "bookReport": r"BR-\d{2,}"}
MAPPED = ("detail", "ideas")            # collections whose entries must carry a family mapping
PAGE_KINDS = {"normal", "cutout", "blank", "menu-front", "menu-back"}
PAGE_PURPOSES = {"vocabulary", "classwork", "homework", "activity", "other"}


def active(k):
    return [x for x in REG.get(k, []) if x.get("status") != "retired"]


TYPES = {x["id"] for k in ("detail", "family", "ideas") for x in active(k)}
FAMILIES = {x["id"] for x in active("family")}
CROSSWALK = {x["id"]: {x["primaryFamily"], *x["alternativeFamilies"]} for k in MAPPED for x in active(k)}
NAME = {x["id"]: x["name"].strip().casefold() for k in MAPPED for x in active(k)}


def task_family_valid(t):
    typ, family = t.get("type"), t.get("family")
    if typ in FAMILIES:
        return family == typ
    return typ in CROSSWALK and family in CROSSWALK[typ]


def distinct_tasks(tasks):
    """Number of different learning operations, never the number of labels.

    A broad family code adds nothing on top of a detailed activity recorded under that family,
    and two detailed activities with the same name under the same family (the same operation
    filed under two skills, such as RDG-07 and CT-07 "Cause and Effect") count once.
    """
    valid = [t for t in tasks if task_family_valid(t)]
    detailed = {(NAME[t["type"]], t["family"]) for t in valid if t["type"] in CROSSWALK}
    broad = {t["type"] for t in valid if t["type"] in FAMILIES}
    return len(detailed) + len(broad - {family for _, family in detailed})


def registry_errors(reg=None):
    """Shape rules that stay true however many entries are added."""
    reg = REG if reg is None else reg
    errors, seen = [], {}
    families = {x.get("id") for x in reg.get("family", []) if isinstance(x, dict)}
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
            if k == "detail":
                if x.get("skill") not in skills:
                    errors.append(f"{i}: skill {x.get('skill')!r} is not listed under skills")
                if i.split("-")[0] != x.get("skill") or i.startswith("BR-"):
                    errors.append(i + ": ID prefix must be the skill code")
            if k in MAPPED or (k == "bookReport" and x.get("primaryFamily") is not None):
                alt = x.get("alternativeFamilies", [] if k == "bookReport" else None)
                codes = [x.get("primaryFamily"), *(alt if isinstance(alt, list) else [None])]
                if not isinstance(alt, list) or len(codes) != len(set(codes)) or not set(codes) <= families:
                    errors.append(i + ": family mapping must use existing family IDs once each")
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
            elif cur["name"] != x["name"] and x["name"] not in cur.get("formerNames", []):
                errors.append(f"{x['id']}: renamed from {x['name']!r} without listing the old name in formerNames")
            elif cur.get("skill") != x.get("skill"):
                errors.append(f"{x['id']}: moved to another skill")
    return errors


POLICY_FILES = ("curriculum/worksheet-rules.json", "curriculum/activity-registry.json")


def policy_commit_errors(sha, ref="origin/main"):
    """A manifest names the commit whose rules it followed. That commit must be approved policy
    (part of main, not a branch or an open PR) and its rules must be the ones this check runs with."""
    def git(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True)
    if not re.fullmatch(r"[0-9a-f]{40}", str(sha)) or git("cat-file", "-e", sha + "^{commit}").returncode:
        return [f"policy commit {str(sha)[:12]} is not in this checkout: fetch main first, then record its full SHA"]
    errors = []
    if git("merge-base", "--is-ancestor", sha, ref).returncode:
        errors.append(f"policy commit {sha[:12]} is not part of {ref}: a branch or an open PR is not approved policy")
    for f in POLICY_FILES:
        old = git("show", f"{sha}:{f}")
        if old.returncode or old.stdout != (ROOT / f).read_bytes():
            errors.append(f"{f} differs between policy commit {sha[:12]} and this checkout: re-validate against the current rules")
    return errors


def bullets(md, heading):
    """The first bullet list under a heading."""
    m = re.search(r"^#+ " + re.escape(heading) + r"\s*\n\s*((?:- .*\n?)+)", md, re.M)
    return [line[2:].strip() for line in m.group(1).splitlines()] if m else None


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
    emitted = set(re.findall(r'"([A-Z]+-\d+/[a-z0-9-]+)"', (ROOT / ".github/scripts/worksheet-artifact-qa.py").read_text(encoding="utf-8")))
    explained = set(re.findall(r"`([A-Z]+-\d+/[a-z0-9-]+)`", check))
    if emitted != explained:
        errors.append("WORKSHEET_QA_CHECKLIST.md: result codes differ from worksheet-artifact-qa.py: " + ", ".join(sorted(emitted ^ explained)))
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
    main = layout.get(worksheet_file(m), [])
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
        if main:
            # Blank backs and cut-out sheets are never homework or exercise pages.
            def content(n):
                return isinstance(n, int) and 0 < n <= len(main) and main[n - 1].get("kind") == "normal"
            check(all(content(p.get("page")) for p in hw), level + ": homework page is not a content page of the worksheet file")
            check(all(content(t.get("page")) for t in tasks if "file" not in t), level + ": task page is not a content page of the worksheet file")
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
            # An exception to a measured check is a decision: it must say which check and why.
            allow = pages[i].get("allow", [])
            check(isinstance(allow, list) and (not allow or str(pages[i].get("allowReason", "")).strip() != ""), "page exception without allowReason")
            if kind == "cutout":
                check(i % 2 == 0 and i+1 < len(kinds) and kinds[i+1] == "blank", "cutout requires recto and blank back")
            if kind == "menu-front":
                check(i % 2 == 0 and i+1 < len(kinds) and kinds[i+1] == "menu-back", "menu pairing")
            if kind == "menu-back":
                check(i > 0 and kinds[i-1] == "menu-front", "orphan menu back")
    check(counts == filemap, "segment page totals")
    for rid in RULES["requiredReviewIds"]:
        r = m.get("reviews", {}).get(rid, {})
        check(r.get("status") == "PASS" or (rid in RULES["conditionalReviewIds"] and r.get("status") == "NA"), rid + ": status")
        check(isinstance(r.get("evidence"), str) and bool(r["evidence"].strip()), rid + ": evidence missing")
    return errors


def self_test():
    import copy
    for problems in (registry_errors(), docs_sync_errors(), private_material_errors()):
        assert not problems, "\n".join(problems)
    assert set(RULES["conditionalReviewIds"]) <= set(RULES["requiredReviewIds"])

    # The registry checks must not depend on how many entries exist: grow a copy and re-check it.
    grown = copy.deepcopy(REG)
    nxt = {k: max(int(re.search(r"\d+$", x["id"]).group()) for x in REG[k]) + 1 for k in COLLECTIONS}
    skill = REG["detail"][0]["skill"]
    family = REG["family"][0]["id"]
    grown["family"].append({"id": f"A{nxt['family']:02d}", "name": "Synthetic family", "ko": "가상"})
    grown["ideas"].append({"id": f"I{nxt['ideas']:02d}", "name": "Synthetic idea", "primaryFamily": family, "alternativeFamilies": []})
    grown["bookReport"].append({"id": f"BR-{nxt['bookReport']:02d}", "name": "Synthetic report", "primaryFamily": None})
    grown["detail"].append({"id": f"{skill}-{1 + max(int(x['id'].split('-')[1]) for x in REG['detail'] if x['skill'] == skill):02d}",
                            "skill": skill, "name": "Synthetic activity", "primaryFamily": family, "alternativeFamilies": []})
    assert not registry_errors(grown), registry_errors(grown)
    assert not stability_errors(REG, grown), "adding entries must not look like a change to existing IDs"
    for breakage in (lambda r: r["detail"].pop(0),                                   # an ID disappears
                     lambda r: r["detail"][0].update(name="Renamed"),                # an ID changes meaning
                     lambda r: r["detail"][0].update(skill=REG["detail"][-1]["skill"])):
        c = copy.deepcopy(grown)
        breakage(c)
        assert stability_errors(REG, c), "a changed ID was not noticed"
    c = copy.deepcopy(grown)
    c["detail"][0].update(name="Renamed", formerNames=[REG["detail"][0]["name"]])
    c["detail"][1]["status"] = "retired"
    assert not stability_errors(REG, c) and not registry_errors(c)
    for breakage in (lambda r: r["ideas"].append(dict(r["ideas"][0])),               # same ID twice
                     lambda r: r["ideas"][0].update(id=r["family"][0]["id"]),        # ID of another collection
                     lambda r: r["detail"][0].update(primaryFamily="A999"),          # unknown family
                     lambda r: r["detail"][0].update(alternativeFamilies=[r["detail"][0]["primaryFamily"]]),
                     lambda r: r["detail"][0].update(id="XX-01"),                    # prefix is not the skill
                     lambda r: r["bookReport"][0].update(id="VOC-99"),
                     lambda r: r["family"][0].update(name=" ")):
        c = copy.deepcopy(grown)
        breakage(c)
        assert registry_errors(c), "a broken registry was accepted"

    assert distinct_tasks([{"type":"VOC-06","family":"A35"},{"type":"A35","family":"A35"}]) == 1
    assert distinct_tasks([{"type":"VOC-06","family":"A35"},{"type":"VOC-07","family":"A35"}]) == 2
    assert distinct_tasks([{"type":"RDG-07","family":"A16"},{"type":"CT-07","family":"A16"}]) == 1
    assert distinct_tasks([{"type":"SPK-08","family":"A22"},{"type":"WRT-03","family":"A19"}]) == 2
    assert distinct_tasks([{"type":"VOC-06","family":"A35"},{"type":"VOC-06","family":"A35"}]) == 1
    assert task_family_valid({"type":"SPL-02","family":"A07"})
    assert not task_family_valid({"type":"SPL-02","family":"A37"})
    assert not task_family_valid({"type":"BR-01","family":"A17"}), "Book Report IDs have no approved family mapping yet"

    name = "2026_DEC_03_Test_Worksheet.pdf"
    pages = [{"kind":"cutout"},{"kind":"blank"}] + [{"kind":"normal"}]*4
    m = {"policyVersion": RULES["version"], "policyCommit": "a"*40, "levels": {},
         "files": [{"name":name,"sha256":"b"*64,"pages":len(pages)}],
         "printSegments":[{"file":name,"pages":pages}],
         "reviews":{x:{"status":"PASS","evidence":"synthetic fixture only"} for x in RULES["requiredReviewIds"]}}
    for k,r in RULES["levels"].items():
        words = ["word"+str(i) for i in range(r["coreWords"])]
        per = r.get("wordsPerVocabularyPage", len(words))
        m["levels"][k]={"coreWords":[{"word":w,"asset":"synthetic-"+w} for w in words],
            "vocabularyPages":[words[i:i+per] for i in range(0, len(words), per)],
            "homework":[{"page":i+3,"purpose":str(i)} for i in range(4)],
            "tasks":[{"page":i+3,"type":"A0"+str(i+1),"family":"A0"+str(i+1),"purpose":str(i)} for i in range(4)]}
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
                   lambda x:x["levels"]["C"]["tasks"][0].update(family="A37"),
                   lambda x:x["levels"]["C"]["tasks"][0].update(type="VOC-06",family="A01"),
                   lambda x:x["levels"]["C"]["tasks"][0].update(type="A02",family="A02")):    # only three kinds left
        c=copy.deepcopy(m)
        change(c)
        assert validate(c), "negative fixture unexpectedly passed"
    assert validate([]) and validate({})
    assert policy_commit_errors("a" * 40, "HEAD") and policy_commit_errors("not a sha", "HEAD")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    clean = subprocess.run(["git", "status", "--porcelain", "--", *POLICY_FILES], cwd=ROOT, capture_output=True, text=True)
    if head.returncode == 0 and clean.returncode == 0 and not clean.stdout.strip():
        assert not policy_commit_errors(head.stdout.strip(), "HEAD"), policy_commit_errors(head.stdout.strip(), "HEAD")
    print("Registry, documents and synthetic manifests are consistent; no real worksheet was checked.")


if __name__ == "__main__":
    try:
        if len(sys.argv) in (3, 4) and sys.argv[1] == "--check-policy-commit":
            errors = policy_commit_errors(*sys.argv[2:])
            print("\n".join(errors) if errors else "Policy commit is part of the approved branch and its rules match this checkout.")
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
        else:
            errors = validate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
            if errors:
                print("\n".join(errors))
                sys.exit(1)
            print("STRUCTURAL MANIFEST PASS — independent artifact QA required")
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
        print("INVALID MANIFEST:", e)
        sys.exit(1)
