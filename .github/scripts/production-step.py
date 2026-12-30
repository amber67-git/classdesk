#!/usr/bin/env python3
"""One step of the private production repository: check the pack of a pull request, prepare the next review, say who acts next.

    production-step.py --repo OWNER/NAME --pr N --checkout DIR

The workflow in .github/production-bus/ runs this after every push and comment. It uses `gh api` with the workflow's own
token. Everything in the pack folder and in the comments is material to check: no text from there is ever run.
"""
import argparse
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("production_gate", HERE / "production-gate.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
WRITER = ["-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
NO_RESULT = "**NO RESULT**"
LABELS = {"owner": "next:owner", "none": "approved"}        # the others are next:<provider>
BRANCH = re.compile(r"claude/pack-(20\d{2}_\d{2}_W\d{2}_[A-Za-z0-9_]+)")


def gh(method, path, body=None):
    run = subprocess.run(["gh", "api", "-X", method, path, *(["--input", "-"] if body is not None else [])], input=json.dumps(body) if body is not None else None,
                         capture_output=True, text=True)
    if run.returncode:
        raise SystemExit(f"GitHub refused {method} {path}: {run.stderr.strip()[:300]}")
    return json.loads(run.stdout) if run.stdout.strip() else None


def all_comments(api, repo, number):
    out, page = [], 1
    while True:
        got = api("GET", f"repos/{repo}/issues/{number}/comments?per_page=100&page={page}")
        out += got
        if len(got) < 100:
            return out
        page += 1


def last_sound(api, repo, git, folder):
    """The newest version whose record this workflow found complete. GitHub says who set a status; a commit's author
    could be typed by anyone. A version with something removed never becomes the one the next version is compared with."""
    for sha in git("log", "-500", "--format=%H", "--", str(folder)).stdout.split():
        for x in api("GET", f"repos/{repo}/commits/{sha}/statuses?per_page=100"):
            if x["context"] == "classdesk/history" and (x.get("creator") or {}).get("login") == gate.RULES["packetMaker"]:
                if x["state"] == "success":
                    return sha
                break           # the newest one counts
    return None


class Overtaken(SystemExit):
    """A newer push is there: its own run gives the result."""


def plain(text, room=180):
    """Words that came from a pack, as they may stand in a comment of the workflow: one line, no mention, no markup of its own."""
    return gate.one_line(text, room).replace("@", "(at)").replace("`", "'").replace("<", "‹")


def message(p_line, state):
    """The announced packet is the first line, because only a first line is believed; everything from the pack comes below it."""
    step = state["next"]
    lines = [*p_line, *([""] if p_line else []), f"**{state['status']}** · {state['stage']} · next: **{step['provider'] or 'nobody'}**", "", step["action"]]
    lines += [f"- {plain(x)}" for x in step["items"][:15]]
    if len(step["items"]) > 15:
        lines.append(f"- and {len(step['items']) - 15} more in HANDOFF.md")
    return "\n".join(lines)


def step(api, repo, number, checkout, artifact=gate.artifact_qa, push=True):
    """Returns the state. Posts a comment only when who acts next, or on what, is different from the last comment.

    An earlier green result never outlives a run that did not finish: the release status is set back before the check
    starts, and whatever stops the check is reported as a failure on the pull request."""
    checkout = Path(checkout).resolve()
    git = lambda *a: subprocess.run(["git", *WRITER, *a], cwd=checkout, capture_output=True, text=True)
    pull = api("GET", f"repos/{repo}/pulls/{number}")
    named = BRANCH.fullmatch(pull["head"]["ref"])
    if pull["state"] != "open" or named is None or (pull["head"].get("repo") or {}).get("full_name") != repo:
        print("Not an open pack pull request of this repository: nothing to do.")
        return None
    folder = checkout / "packs" / named.group(1)
    comments = all_comments(api, repo, number)
    mine = [c for c in comments if gate.from_workflow(c)]
    if not mine and not (folder / "job.json").is_file():
        print(f"packs/{named.group(1)}/job.json is not there yet: nothing to do.")
        return None
    labels = [x["name"] for x in pull.get("labels", []) if x["name"].startswith("next:") or x["name"] == LABELS["none"]]

    def mark(context, result, text):
        api("POST", f"repos/{repo}/statuses/{git('rev-parse', 'HEAD').stdout.strip()}", {"context": context, "state": result, "description": gate.one_line(text, 140)})

    def tell(text, label):
        """The label goes off and on again, so that an agent waiting for it is woken for each new step. It is there before the
        comment: a trigger that starts on a comment and filters by label finds it."""
        news = not mine or mine[-1]["body"] != text
        if not news and label in labels:
            return
        for old in labels:
            api("DELETE", f"repos/{repo}/issues/{number}/labels/{old.replace(':', '%3A')}")
        api("POST", f"repos/{repo}/issues/{number}/labels", {"labels": [label]})
        if news:
            api("POST", f"repos/{repo}/issues/{number}/comments", {"body": text})

    mark("classdesk/release", "pending", "Being checked")
    if LABELS["none"] in labels:
        api("DELETE", f"repos/{repo}/issues/{number}/labels/{LABELS['none']}")
        labels.remove(LABELS["none"])
    try:
        state, announced = look(api, repo, git, checkout, folder, comments, any(not c["body"].startswith(NO_RESULT) for c in mine), artifact)
        save(git, folder, state, pull["head"]["ref"] if push else None)
    except Overtaken:
        raise
    except (Exception, SystemExit) as e:
        mark("classdesk/release", "failure", "The check itself stopped: no result")
        tell(f"{NO_RESULT} · next: **{gate.ROLES['reviewer']}**\n\nThe check stopped before it had a result. Nothing earlier counts for this version.\n- {plain(f'{type(e).__name__}: {e}', 300)}",
             "next:" + gate.ROLES["reviewer"])
        raise
    whole = not any(x["code"].startswith("LOP-03/") for x in state["problems"])
    mark("classdesk/history", "success" if whole else "failure", "Issues, packets and reviews are all still there" if whole else "Something recorded earlier was changed or removed")
    mark("classdesk/release", "success" if state["status"] == "APPROVED" else "failure" if state["gates"].get(state["stage"]) == "FAIL" else "pending",
         f"{state['status']} · {state['stage']} · next: {state['next']['provider'] or 'nobody'}")
    tell(message(announced, state), LABELS.get(state["next"]["actor"]) or "next:" + str(state["next"]["provider"]))
    return state


def look(api, repo, git, checkout, folder, comments, seen_before, artifact):
    """(the state of the pack, the lines that announce a packet made in this run)"""
    if not (folder / "job.json").is_file():
        raise SystemExit("job.json was removed from a pack that was already checked")
    links = [str(x.relative_to(checkout)) for x in folder.rglob("*") if x.is_symlink()]
    if links or folder.resolve() != folder:
        raise SystemExit("REFUSED: a pack folder holds files, not links: " + ", ".join(links[:5]))
    last, announced = last_sound(api, repo, git, folder), []
    with tempfile.TemporaryDirectory() as tmp:
        earlier = None
        if last:
            subprocess.run(["git", "worktree", "add", "--detach", tmp + "/w", last], cwd=checkout, check=True, capture_output=True)
            earlier = Path(tmp) / "w" / folder.relative_to(checkout)
        more = {"history": earlier, "artifact": artifact, "no_history": seen_before and last is None}
        try:
            state = gate.check(folder, comments, **more)
            wanted = next((x["where"] for x in state["problems"] if x["code"] == "REV-07/packet-needed"), None)
            if wanted and state["next"]["actor"] == "engineer":
                made, _ = gate.new_packet(folder, wanted, comments, artifact=artifact)
                if made:
                    announced.append(gate.packet_line(made))
                    note = {"user": {"login": gate.RULES["packetMaker"]}, "body": announced[0]}
                    state = gate.check(folder, comments + [note], **more)
        finally:
            if last:
                subprocess.run(["git", "worktree", "remove", "--force", tmp + "/w"], cwd=checkout, capture_output=True)
    return state, announced


def save(git, folder, state, branch):
    added = git("add", "-A", "-f", "--", str(folder))       # -f: an ignore file must not keep a review out of the record
    if added.returncode:
        raise SystemExit("The result could not be recorded: " + added.stderr[-300:])
    if git("diff", "--cached", "--quiet").returncode:
        done = git("commit", "-m", gate.one_line(f"{state['packId']} r{state['revision']}: {state['status']}, stage {state['stage']}", 120))
        if done.returncode:
            raise SystemExit("The result could not be committed: " + done.stderr[-300:])
        if branch and git("push", "origin", f"HEAD:refs/heads/{branch}").returncode:
            raise Overtaken("Someone pushed in the meantime. The run for that push checks the pack again.")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pr", required=True, type=int)
    ap.add_argument("--checkout", required=True)
    a = ap.parse_args()
    state = step(gh, a.repo, a.pr, a.checkout)
    if state:
        gate.show(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
