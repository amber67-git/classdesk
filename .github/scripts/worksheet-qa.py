"""Structural manifest validation. No claim of inspecting actual PDF contents."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES = json.loads((ROOT / "curriculum/worksheet-rules.json").read_text())
REG = json.loads((ROOT / "curriculum/activity-registry.json").read_text())
TYPES = {x["id"] for k in ("detail", "family", "ideas") for x in REG[k]}
FAMILIES = {x["id"] for x in REG["family"]}
CROSSWALK = {x["id"]: {x["primaryFamily"], *x["alternativeFamilies"]}
             for k in ("detail", "ideas") for x in REG[k]}

def task_family_valid(t):
    typ, family = t.get("type"), t.get("family")
    if typ in FAMILIES:
        return family == typ
    return typ in CROSSWALK and family in CROSSWALK[typ]

def distinct_tasks(tasks):
    # Do not count a broad label as another task on top of its detailed member.
    details = {t["type"] for t in tasks if task_family_valid(t) and t["type"] in CROSSWALK}
    represented = {t["family"] for t in tasks if task_family_valid(t) and t["type"] in details}
    broad = {t["type"] for t in tasks if task_family_valid(t) and t["type"] in FAMILIES}
    return len(details) + len(broad - represented)


def validate(m):
    errors = []
    def check(ok, msg):
        if not ok:
            errors.append(msg)
    check(m.get("policyVersion") == RULES["version"], "policy version")
    check(bool(re.fullmatch(r"[0-9a-f]{40}", m.get("policyCommit", ""))), "policy commit SHA")
    check(set(m.get("levels", {})) == set(RULES["levels"]), "level keys")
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
    files = m.get("files", [])
    check(bool(files), "no files")
    filemap = {f.get("name"): f.get("pages") for f in files}
    check(len(filemap) == len(files), "duplicate files")
    for f in files:
        check(bool(re.fullmatch(RULES["filenamePattern"], f.get("name", ""))), "filename")
        check(bool(re.fullmatch(r"[0-9a-f]{64}", f.get("sha256", ""))), "file hash declaration")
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
            check(kind in {"normal", "cutout", "blank", "menu-front", "menu-back"}, "unknown page kind")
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
    assert len(REG["detail"]) == 82 and len(REG["family"]) == 37 and len(REG["ideas"]) == 10
    assert len(TYPES) == 129
    assert len(CROSSWALK) == len(REG["detail"]) + len(REG["ideas"])
    for k in ("detail", "ideas"):
        for x in REG[k]:
            codes = [x["primaryFamily"], *x["alternativeFamilies"]]
            assert len(codes) == len(set(codes)) and set(codes) <= FAMILIES
    assert distinct_tasks([{"type":"VOC-06","family":"A35"},{"type":"A35","family":"A35"}]) == 1
    assert distinct_tasks([{"type":"VOC-06","family":"A35"},{"type":"VOC-07","family":"A35"}]) == 2
    assert task_family_valid({"type":"SPL-02","family":"A07"})
    assert not task_family_valid({"type":"SPL-02","family":"A37"})
    name = "2026_DEC_03_Test_Worksheet.pdf"
    m = {"policyVersion": RULES["version"], "policyCommit": "a"*40, "levels": {},
         "files": [{"name":name,"sha256":"b"*64,"pages":2}],
         "printSegments":[{"file":name,"pages":[{"kind":"cutout"},{"kind":"blank"}]}],
         "reviews":{x:{"status":"PASS","evidence":"synthetic fixture only"} for x in RULES["requiredReviewIds"]}}
    for k,r in RULES["levels"].items():
        words = ["word"+str(i) for i in range(r["coreWords"])]
        m["levels"][k]={"coreWords":[{"word":w,"asset":"synthetic-"+w} for w in words],
            "vocabularyPages":[words] if k!="DE" else [words[:6],words[6:]],
            "homework":[{"page":i+1,"purpose":str(i)} for i in range(4)],
            "tasks":[{"page":i+1,"type":"A0"+str(i+1),"family":"A0"+str(i+1),"purpose":str(i)} for i in range(4)]}
    assert not validate(m), validate(m)
    for change in (lambda x:x["levels"]["AB"]["coreWords"].pop(),
                   lambda x:x["levels"]["C"]["homework"].pop(),
                   lambda x:x["levels"]["DE"]["coreWords"][0].update(asset=""),
                   lambda x:x["printSegments"][0]["pages"][1].update(kind="normal"),
                   lambda x:x["reviews"]["IMG-01"].update(status="NOT CHECKED"),
                   lambda x:x["reviews"]["SRC-01"].update(evidence=""),
                   lambda x:x["levels"]["C"]["tasks"][0].update(type="unknown"),
                   lambda x:x["levels"]["C"]["tasks"][0].update(family="A37"),
                   lambda x:x["levels"]["C"]["tasks"][0].update(type="VOC-06",family="A01")):
        c=copy.deepcopy(m)
        change(c)
        assert validate(c), "negative fixture unexpectedly passed"
    print("Synthetic structural regression checks passed; real artifacts not certified.")

if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("expected manifest path or --self-test")
        if sys.argv[1] == "--self-test":
            self_test()
        else:
            errors = validate(json.loads(Path(sys.argv[1]).read_text()))
            if errors:
                print("\n".join(errors))
                sys.exit(1)
            print("STRUCTURAL MANIFEST PASS — independent artifact QA required")
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
        print("INVALID MANIFEST:", e)
        sys.exit(1)
