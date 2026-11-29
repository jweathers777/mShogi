---
id: MSH-292
title: Cross-Game Transfer Learning
status: Ready
assignee: []
created_date: '2026-11-29T14:02:00Z'
labels:
  - model:large
  - effort:max
dependencies:
  - MSH-135
documentation:
  - docs/m5/learned-evaluation.md
priority: medium
ordinal: 276000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The mShogi games share pieces, movement ideas and strategic themes. A model trained for one game could be a useful starting point for another, which could save data and compute. This research establishes whether transfer gives a measurable benefit; a well-supported negative result is valid. The method is not prescribed. This task is not a prerequisite for MSH-55, MSH-135, M5 closure or a product release, and it is separate from MSH-59. The dependency on MSH-135 can be narrowed later to the completed game-specific subtasks that a comparison needs.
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
