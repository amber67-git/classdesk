# Product direction

ClassDesk reduces teaching preparation and administrative work. Current single-operator app must remain reliable while future commercialization is considered separately.

Core flows: student/schedule → lesson preparation; assessment → curriculum/worksheet; actual lesson progress → future planning; lesson/payment records → accurate reconciliation.

## Personalized worksheets (target, not implemented status)
- Latest valid test result by skill is the default. Persistent teacher override wins. Missing is unset; do not infer from Overall. Preserve existing class group semantics.
- Reading, listening, speaking, writing and read-aloud story comprehension are separate. Story comprehension has no test in the current proposal.
- Register approved PDF packs with page manifest once per curriculum; select pages deterministically by stable IDs, skill level, activity, dependencies, lesson profile and page budget (default eight, configurable).
- Prefer exact compatible levels, with A/B, C, D/E pack mapping. Missing inputs, incompatible pages and mandatory activities exceeding budget must be visible.
- Curriculum row Print → personalized PDF/preview/system print dialog. No AI generation at print time. Preserve source and A4 geometry. Temporary override does not alter profile; printing is not completion.
- Reuse existing code and UI; deliver the minimal reliable flow before optional batch and analytics features.
