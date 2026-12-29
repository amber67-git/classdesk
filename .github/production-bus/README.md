# ClassDesk production (private)

This repository carries worksheet packs from one AI to the other. It holds teaching material, so it stays private.

- One pack is one pull request. Its branch is `claude/pack-<pack ID>` and its files are in `packs/<pack ID>/`.
- After every push and comment the workflow measures the pack again, prepares the next review, writes `HANDOFF.md`, and labels the pull request with who acts next.
- `next:chatgpt` and `next:claude` wake the agent whose turn it is. `next:owner` means a decision that only the owner can make.
- The commit status `classdesk/release` turns green only after the owner typed the approval line for that exact PDF.

Set up once, by the owner:

1. Keep the repository private. Give both AIs access to it.
2. Add the repository secret `CLASSDESK_SEAL_KEY`: any long random text, given to neither AI. The workflow does not run without it.
3. In each AI, one trigger for this repository, with its prompt from `prompts/`. Claude: the pull request event "labeled", filtered by the label `next:claude`; give it this repository first and classdesk second. ChatGPT: new comments on pull requests, filtered by the label `next:chatgpt`; its documentation names the label as a filter, not as an event. Try both with a first pack: whether what the workflow writes starts them has to be seen once.
4. If the plan offers rules for private repositories, forbid force pushes to `claude/pack-*`.

Three lines count only when the owner types them as a comment: `APPROVE …` as REPORT.md shows it, `CONTINUE <issue ID>`, and `CONTINUE review:<kind>`.

The rules, the file formats and every result code are in `docs/curriculum/PRODUCTION_PIPELINE.md` of the public classdesk repository, at the commit named in `.github/workflows/gate.yml`. The prompts for both agents are in `prompts/`.

No student name, no student work and no credential belongs here, private or not.
