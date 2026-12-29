---
id: MSH-135
title: Six-Game Learned Evaluation
status: To Do
assignee: []
created_date: '2026-11-08T13:07:00Z'
updated_date: '2026-12-29T17:31:00Z'
labels:
  - model:large
  - effort:xhigh
dependencies:
  - MSH-306
documentation:
  - docs/m5/strength-roadmap.md
  - docs/design.md
  - docs/m5/learned-evaluation.md
  - docs/m5/cross-game-learning.md
priority: high
ordinal: 137000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Extend the shared learned-evaluation lifecycle to the other supported games. Prioritize a qualified Chu evaluator and repeated self-improvement, followed by Tenjiku. Select representation, capacity and training parameters per game. Use equal-time qualification and independently scoped research on future larger variants to pursue ultimately superhuman play.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The approved Chu pilot documents reproducible game-specific data, training, native inference and equal-time evaluation against the accepted Chu classical baseline.
- [ ] #2 Each approved generation or pilot records its rules profile, teacher identity, assets, compute cost and fresh evaluation families, and shares the stack where supported by game semantics.
- [ ] #3 Chu and then Tenjiku have game-specific plans for repeated generations. Each claim of improvement is based on equal-time qualification against the prior qualified generation and measured classical regression.
- [ ] #4 Independent target-game training remains available as a control for any later cross-game study, and shared tooling has independently checked rules, inference, cancellation, model identity and data separation.
- [ ] #5 Every substantial campaign and formal qualification is separately approved. Each game records evidence, limits and a stop or continuation decision.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Acceptance criteria have supporting evidence; failed or unavailable checks are not presented as passed.
- [ ] #2 Applicable independent review is recorded and material findings are resolved.
- [ ] #3 Relevant documentation and follow-up tasks are current.
- [ ] #4 The result is integrated into the recorded integration branch with a durable completion or handoff summary.
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-29 (John): revised to extend the validated iterative learning infrastructure of MSH-55 to the other five games and both Tenjiku profiles; different architectures and methods per game are allowed. Earlier criteria 1-3 are kept in criteria 1, 2, 5 and 6. Depends on MSH-55 only.

John prioritizes MSH-135.2 (Chu Shogi Learned-Evaluation Pilot) ahead of Tori Shogi and Standard Shogi S2 while Chess qualification proceeds. The Chu pilot has its own proposed cap in doc-4 and awaits approval. The full cross-game qualification program still depends on MSH-55.

John approved MSH-135.2 and its US$30 Chu-only cap on 2026-12-13. The pilot can proceed alongside Chess qualification.

John shifted primary research to Chu, then Tenjiku, then prospective Dai Dai and larger variants. MSH-135 depends directly on the delivered shared stack (MSH-306), and game-specific tasks own their actual prerequisites. Existing approved pilots retain their scope and budgets. Standard Shogi S2 remains separately approved work.

MSH-135.2 closed at US$7.87 with three all-loss fits. John requested a diagnostic and controlled architecture proposal using existing assets ahead of new data. MSH-135.5 and doc-6 record that study, an expected US$4.50–15 and a proposed incremental US$20 cap. Paid work awaits approval. Classical Chu remains the default.

The approved MSH-135.5 study has closed its playing screen. Plain width 1,024 beat the matched width-64 control on held-family moves in both seeds, then scored 1/32 against classical at 60+0.6. A0 scored 0/32. The study charged US$8.105394 of US$20, including shared allowances. Hold larger expenditure. MSH-135.6 proposes diagnosis on existing traces. MSH-135.4 carries measurements into a separately authorized Tenjiku pilot. Dai Dai and larger games need named rules, independent fixtures and a playable baseline before training estimates. See doc-7.

MSH-135.7 completed the pairwise-ranking repair. Matched training on 479 archived opening forks did not improve confirmation move choice across two seeds, and reduced accuracy on withheld forks. Stop the repair and retain classical Chu. No playing screen or new training campaign follows. The full report and US$1.0282 ledger are in doc-7.

John advanced the MSH-292 and MSH-293 design investigation ahead of the MSH-135.8 curriculum. MSH-135.9 through MSH-135.11 stay deferred until separately approved. The design recommends probing existing donors on archived Chu data first, then checking independent return feasibility before any corpus fit. Keep classical Chu as default.

John prioritized MSH-135.12 on December 29. Test the training hypotheses in DOC-10 before reconsidering MSH-293.1. Preserve the earlier results for the tested recipes. The long-term goal is independent learning beyond the classical evaluator.
<!-- SECTION:NOTES:END -->
