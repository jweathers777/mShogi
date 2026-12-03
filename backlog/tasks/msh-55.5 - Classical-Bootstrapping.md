---
id: MSH-55.5
title: Classical Bootstrapping
status: Ready
assignee: []
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T09:18:00Z'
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
- [ ] #1 Before substantial data generation, training or formal qualification, obtain John’s approval of a campaign proposal. Justify model capacity, corpus size and teacher search effort against practical equal-thinking-time strength using measured throughput, data yield, native inference cost and relevant supporting evidence. Record estimated cost, feasibility, expected benefit and stopping criteria. Request more compute when the evidence warrants it. The campaign is not divided into smaller runs to avoid approval.
- [ ] #2 Training data comes from mShogi's classical Chess engine (search evaluations, game outcomes or both) through MSH-55.2. No external engine is a teacher.
- [ ] #3 The first learned generation is trained and exported through MSH-55.3, with its identity and ancestry recorded.
- [ ] #4 An SPRT match at equal thinking time against the frozen classical Chess engine shows a statistically supported improvement. Equal-node results, tactical and blunder suites, search speed and training loss are recorded as diagnostics.
- [ ] #5 The qualified generation and the classical baseline are kept and retrievable for regression measurement.
- [ ] #6 The task notes record the commits compared, command, machine, result, cost and storage path of each run.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 contains the first reference estimate for bootstrap and formal qualification. Obtain John's decision on the revised proposal before launch. Freeze the classical executable for both roles, use data from MSH-55.2, train/export via MSH-55.3, and test the MSH-55.4 engine at equal clocks. Keep samples, checkpoints, and verified match pairs so budget pauses resume at the next unused seed or training step.

2026-12-03 (John): Revise the MSH-55.1 estimate before requesting campaign approval. Treat 49,345 parameters and roughly 197,000 training positions as reference sizing. Show why the proposed model, corpus and teacher search give a credible route to practical gain, and what material additional compute would buy if the measurements support scaling. The initial $10 proposal is superseded as the basis for sizing. No campaign budget has been approved.
<!-- SECTION:NOTES:END -->
