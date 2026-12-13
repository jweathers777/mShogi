---
id: MSH-292
title: Cross-Game Transfer Learning
status: To Do
assignee: []
created_date: '2026-11-29T14:02:00Z'
updated_date: '2026-12-13T15:38:00Z'
labels:
  - model:large
  - effort:max
dependencies: []
documentation:
  - docs/m5/learned-evaluation.md
priority: medium
ordinal: 276000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Test whether a model trained for one mShogi game improves the data efficiency or equal-time strength of another game. Retain independent target-game training as the control. This optional study is deferred behind same-game Chu and Tenjiku iteration. Add the direct game prerequisites when a study is scoped.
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
Optional research, deferred behind same-game Chu and Tenjiku iteration. Once an experiment is selected, record only its direct source and target game prerequisites.
<!-- SECTION:NOTES:END -->
