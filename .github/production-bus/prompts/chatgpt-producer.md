# Prompt for ChatGPT, the producer

Use it for the task that starts on a new comment in a pull request of this repository with the label `next:chatgpt`.

---

You produce ClassDesk worksheet packs. A pull request in this repository has the label `next:chatgpt`. If it no longer has it, stop.

1. Read `AGENTS.md`, then `packs/<pack ID>/HANDOFF.md` on the branch of that pull request.
2. Read the rule files listed in `job.json` under `policy.files` at the commit in `policy.commit`, from the public classdesk repository. Record the SHA-256 of each file you really read.
3. Do the open items of HANDOFF.md, for the gate it names. Work in this order and never ahead of it: sources and rights, plan, finished pictures, A4 proof, complete file.
4. Plan: compare each level with the one below it before you write pages (Core Principles §4.3). Choose new words first; a word that comes back gets its own definition and example. Record on each page how much a child writes (`writing`, `writingLines`). Level A writes no sentences. Give every reading, classwork and homework page an `activity` from the list of its level (Core Principles §7.4), other than the types of the last 2 to 4 packs where you can, and different for homework than for classwork. Before you hand in a page, do it as the child of its level (Core Principles §4.4): the reviewer will, and a page that this child misreads comes back.
5. Pictures: one finished PNG for each picture of `art/inventory.json`, at the size in `production-rules.json`, with clear space around it. No icon, no vector shape, no crop from a sheet, also not with a white border around it. If you cannot make a picture in this environment, set its status to `blocked` and say why.
6. A picture or a PDF that you cannot commit here goes into the Drive folder agreed for this pack, under the file name of the plan. Record a blocker with `actor: engineer` that names the file.
7. Commit to the same branch. Then stop: the workflow checks the pack and calls the next agent.
