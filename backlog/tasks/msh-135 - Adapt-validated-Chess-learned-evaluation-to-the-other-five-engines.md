---
id: MSH-135
title: Six-Game Learned Evaluation
status: Ready
assignee: []
created_date: '2026-11-08T13:07:00Z'
updated_date: '2026-12-13T12:11:00Z'
labels:
  - model:large
  - effort:xhigh
dependencies:
  - MSH-55
documentation:
  - docs/m5/strength-roadmap.md
  - docs/design.md
  - docs/m5/learned-evaluation.md
priority: high
ordinal: 137000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
After MSH-55 (Iterative Learned Evaluation) validates the iterative learning system in Chess, extend it to Standard Shogi, Xiangqi, Tori Shogi, Chu Shogi and both accepted Tenjiku Shogi profiles (Adams and Muller). The learning process is shared; feature representations, network architectures, training objectives and native inference can differ per game where justified (for example hands and drops, large boards, compound moves). Create game-specific subtasks when the Chess results give sufficient information. This task is not an M5 closure gate (MSH-56). Program rules: docs/m5/learned-evaluation.md.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 For each of Standard Shogi, Xiangqi, Tori Shogi, Chu Shogi, Tenjiku Adams and Tenjiku Muller, the accepted classical engine is the recorded baseline, and a research scope (features, action and history requirements, data provenance, regeneration) is recorded in a game-specific subtask created from the MSH-55 results.
- [ ] #2 Each game uses the validated MSH-55 data, training and model lifecycle. Game-specific features, architectures, training objectives and native inference are used where justified; Chess features or architecture are not assumed to transfer.
- [ ] #3 For each game, a learned evaluator shows a statistically supported playing-strength improvement over its classical baseline at equal thinking time. Iterative generations are used where the Chess results show that they help.
- [ ] #4 Independent target-game training (only that game's mShogi data, no transferred weights) stays available as the experimental control for Cross-Game Transfer Learning and Multi-Game Pretraining.
- [ ] #5 Game-specific learned implementations are independently verified, with truthful model and profile identities, dataset separation, and correct rules, execution, cancellation and saved records.
- [ ] #6 Substantial campaigns and formal qualification run only with an owner-approved proposal. Improvement, regressions and limitations are independently assessed and documented per game; loss curves or small development matches never replace formal strength results.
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
<!-- SECTION:NOTES:END -->
