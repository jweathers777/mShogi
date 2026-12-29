---
id: MSH-293
title: Multi-Game Pretraining
status: To Do
assignee: []
created_date: '2026-11-29T14:02:00Z'
updated_date: '2026-12-29T17:31:00Z'
labels:
  - model:large
  - effort:max
dependencies: []
references:
  - MSH-292.1
documentation:
  - docs/m5/learned-evaluation.md
  - docs/m5/cross-game-learning.md
  - docs/m5/rule-generalization.md
priority: low
ordinal: 277000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Test whether pretraining on several mShogi games improves game-specific learning while keeping separate native inference for each game. A well-supported negative result is valid. John advanced the joint design with MSH-292 ahead of the Chu curriculum. Implementation and experiments await separate approval.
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
MSH-292.1 includes this design. MSH-293.1 proposes a rules-only generalization test with Chu held out. Any later value study must compare joint, sequential and independent learning, include total costs and test equal-time strength. No shared production model or campaign is approved.

MSH-311 recommends MSH-293.1 as a rules-only study before any value transfer proposal. Approval is pending. Separate native evaluators remain in scope for the parent.

John prioritized MSH-135.12 on December 29. Test the training hypotheses in DOC-10 before reconsidering MSH-293.1. Preserve the earlier results for the tested recipes. The long-term goal is independent learning beyond the classical evaluator.
<!-- SECTION:NOTES:END -->
