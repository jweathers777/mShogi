---
id: MSH-293
title: Multi-Game Pretraining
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
priority: low
ordinal: 277000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A shared representation trained on positions from several mShogi games could be a better starting point for game-specific models than any single source game. This research tests that idea. It must not require a shared production model or reduce game-specific inference efficiency. A well-supported negative result is valid. This task is not a prerequisite for MSH-55, MSH-135, M5 closure or a product release, and it is separate from MSH-59. The dependency on MSH-135 can be narrowed later to the completed game-specific subtasks that the study needs.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The research question and method (which games, which shared representation, how game-specific specialization follows) are recorded with reasons.
- [ ] #2 Results compare multi-game pretraining with independent training and, where results exist, with sequential transfer from Cross-Game Transfer Learning (MSH-292).
- [ ] #3 Results report target-game training efficiency, total compute including pretraining, eventual playing strength at equal thinking time, generalization and inference overhead.
- [ ] #4 No shared production model is required, and game-specific inference efficiency is not reduced to support the study.
- [ ] #5 Substantial campaigns run only with an owner-approved proposal (estimated cost, feasibility, expected benefit, stopping criteria).
- [ ] #6 The conclusion is supported by the evidence, including a negative result. Adoption into the product, if justified, gets a separate task.
<!-- AC:END -->
