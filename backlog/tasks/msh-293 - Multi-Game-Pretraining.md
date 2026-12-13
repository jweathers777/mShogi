---
id: MSH-293
title: Multi-Game Pretraining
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
priority: low
ordinal: 277000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Test whether pretraining on several mShogi games improves game-specific learning while keeping separate native inference for each game. A well-supported negative result is valid. This optional study is deferred behind same-game Chu and Tenjiku iteration. Add the direct game prerequisites when a study is scoped.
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

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Optional research, deferred behind same-game Chu and Tenjiku iteration. Once an experiment is selected, record only its direct game prerequisites.
<!-- SECTION:NOTES:END -->
