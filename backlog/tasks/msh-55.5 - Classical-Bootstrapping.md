---
id: MSH-55.5
title: Classical Bootstrapping
status: Ready
assignee: []
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-02T19:34:00Z'
labels:
  - model:large
  - effort:high
milestone: m-5
dependencies:
  - MSH-55.3
  - MSH-55.4
documentation:
  - docs/m5/learned-evaluation.md
  - docs/m5/strength-roadmap.md
parent_task_id: MSH-55
priority: high
ordinal: 273000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Without external teachers, mShogi's classical Chess engine is the first source of training knowledge. The first generation shows whether the complete pipeline produces playing strength.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 An owner-approved proposal (estimated cost, feasibility, expected benefit, stopping criteria) exists before the substantial data generation or training campaign and before formal qualification. The campaign is not divided into smaller runs to avoid this approval.
- [ ] #2 Training data comes from mShogi's classical Chess engine (search evaluations, game outcomes or both) through MSH-55.2. No external engine is a teacher.
- [ ] #3 The first learned generation is trained and exported through MSH-55.3, with its identity and ancestry recorded.
- [ ] #4 An SPRT match at equal thinking time against the frozen classical Chess engine shows a statistically supported improvement. Equal-node results, tactical and blunder suites, search speed and training loss are recorded as diagnostics.
- [ ] #5 The qualified generation and the classical baseline are kept and retrievable for regression measurement.
- [ ] #6 The task notes record the commits compared, command, machine, result, cost and storage path of each run.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 contains the single proposed budget for bootstrap and formal qualification. Obtain John's decision before launch. Freeze the classical executable for both roles, use data from MSH-55.2, train/export via MSH-55.3, and test the MSH-55.4 engine at equal clocks. Keep samples, checkpoints, and verified match pairs so budget pauses resume at the next unused seed or training step.
<!-- SECTION:NOTES:END -->
