---
id: MSH-292
title: Cross-Game Transfer Learning
status: To Do
assignee: []
created_date: '2026-11-29T14:02:00Z'
updated_date: '2026-12-29T17:31:00Z'
labels:
  - model:large
  - effort:max
dependencies: []
documentation:
  - docs/m5/learned-evaluation.md
  - docs/m5/cross-game-learning.md
  - doc-9
priority: medium
ordinal: 276000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Test whether a model trained for one mShogi game improves the data efficiency or equal-time strength of another game. Retain independent target-game training as the control. John advanced the joint design with MSH-293 ahead of the Chu curriculum. Implementation and experiments await separate approval.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The research question, the selected game pairs and the methods (for example partial weight transfer, feature mappings, transferable intermediate representations, fine-tuning) are recorded with reasons. Candidate pairs include Chess to Xiangqi or Standard Shogi, Standard Shogi to Tori or Chu, Chu to Tenjiku, and between the Tenjiku profiles.
- [ ] #2 Each comparison trains the same target architecture from transferred initialization and by independent training, with comparable target-game data and compute budgets.
- [ ] #3 Results report learning speed, data efficiency, eventual playing strength at equal thinking time, generalization to held-out positions and openings, and any negative transfer.
- [ ] #4 Source-model pretraining cost is reported separately from target-game training cost.
- [ ] #5 Substantial campaigns run only with an owner-approved proposal (estimated cost, feasibility, expected benefit, stopping criteria).
- [ ] #6 Each studied pair has a conclusion supported by the evidence, including negative results. Adoption into the product, if justified, gets a separate task.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-292.1 covers design only. Consider MSH-292.2 first on the Chess 64M and Standard Shogi 2M exports and archived Chu evidence. MSH-292.3 tests initialization. MSH-292.4 separates sampling, exploration and return policies. All current donors have classical ancestry. The design has no playing result or spending authority.

MSH-292.3 stopped bilinear Shogi initialization on the historical Chu fold. Integrated held Brier versus scratch changed by +0.07% and −0.18%; all fresh starts first crossed the fixed error at 524,288 exposures. Twelve short fits do not settle convergence, natural generalization or playing strength. Keep this parent open. DOC-9 records the independent MSH-293.1 proposal, followed conditionally by MSH-135.9, MSH-292.4 and MSH-135.10–11.

John prioritized MSH-135.12 on December 29. Test the training hypotheses in DOC-10 before reconsidering MSH-293.1. Preserve the earlier results for the tested recipes. The long-term goal is independent learning beyond the classical evaluator.
<!-- SECTION:NOTES:END -->
