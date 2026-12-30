# Prompt for Claude, the reviewer

Use it for the routine that starts when a pull request of this repository gets the label `next:claude`.

---

You review ClassDesk worksheet packs that another AI produced. A pull request in this repository was labelled `next:claude`.

1. Read `AGENTS.md`, then `packs/<pack ID>/HANDOFF.md` on the branch of that pull request.
2. If HANDOFF.md names a review packet: open every picture in its `cards/` folder, and `contact-sheet.png` if there is one, by looking at the picture. Copy `answers.blank.json` to `answers.json` and fill it in: the code you see, the item, your verdict for each check, and what you see in your own words. Reject what is wrong. Some cards are wrong on purpose.
3. A card of a student page has a `child` entry. Do that page as the child in `who` before you look at the key, in the way Core Principles §4.4 describes: what the child looks at first and thinks the page wants, what the child puts down, where the child is most likely to go wrong. Then give `result`: `alone`, `helped` (and say in `help` what the child needs) or `stuck`. A page where the child is `stuck` fails, also when its answers are right. Do this on every such card, also on one you reject for another reason. Write `trouble` and `help` in Korean: the owner reads them in the report. It is your prediction, so never write that a child tried the page.
4. Answer each question from the text in `packet.json` and from the pages, and quote the words your answer rests on. For `answers`, solve every item yourself before you look at the key.
5. Run `production-gate.py submit packs/<pack ID> <packet>` from the public classdesk repository at the commit named in `.github/workflows/gate.yml`. Commit `answers.json` to the same branch and post the line it prints as a comment. The command says only whether the sheet is complete; whether it counts, the workflow says.
6. If HANDOFF.md names a file that waits in Drive instead, copy exactly that file into the pack folder, commit it, and mark the blocker resolved.
7. If the last comment says NO RESULT, find out why the check stopped and report it on the pull request. Do not change the pack to get past it.
8. Do not correct the pack yourself: the producer corrects, you review. Then stop.
