# Worksheet validation

Read AGENTS.md and the linked curriculum documents at the same approved main commit. The JSON registry has the 82 recovered detailed activities, 37 HM families, and 10 proposed ideas. It is not a complete recovery of the earlier Weekly Learning Pack v2.

The validator is a structural manifest gate, not an AI grader. Run:

    python3 .github/scripts/worksheet-qa.py manifest.json
    python3 .github/scripts/worksheet-qa.py --self-test

Manifest shape: policyVersion, policyCommit (40-character SHA), levels (AB/C/DE: coreWords [{word,asset}], vocabularyPages [list of word arrays], tasks [{type,family,purpose,page}], homework [{page,purpose}]), files [{name,sha256,pages}], printSegments [{file,pages:[{kind}]}], reviews {checkId:{status,evidence}}. Page kinds: normal, cutout, blank, menu-front, menu-back. Page numbers are 1-based. Each print segment is independent. Reviews require evidence; conditional NEWS-01/RP-01/REG-01 may be NA with justification. Other checks require PASS. This version checks declarations, not actual PDF bytes, image crops, typography, answers, semantic accuracy, page rasterization or GitHub freshness. A passing manifest alone is not release approval. Run independent PDF/asset review privately against actual hashes and attach evidence. Do not commit actual student packs, private source materials or answer maps to the public repository.

Crosswalk: each detail/idea has a primaryFamily and optional alternativeFamilies. Set task.family to one of these based on the actual activity; for a family-only task, family equals type. A family-only label does not add to the detailed task count when another selected detail already represents that family. Human review still checks whether distinct IDs actually represent distinct learning operations. The original HM classifications are preserved; the proposed mappings require educational review.

CI runs synthetic regression tests on the validator. Future work: connect real artifact extraction, manifest generation and private QA evidence, plus configure required status checks with owner approval. Existing app CI remains separate.
