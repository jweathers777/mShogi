---
id: MSH-55.5
title: Classical Bootstrapping
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T11:55:00Z'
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
- [ ] #1 Before substantial data generation, training or formal qualification, obtain John’s approval of a campaign proposal. Compare plausible model sizes, corpus sizes and teacher search effort, then choose the configuration with the best supported path to practical equal-thinking-time strength. Use measured data yield, teacher quality and cost, training behavior, and native search throughput. Where evidence is insufficient, use a bounded comparison that can change the choice and retain unfavorable results. Record estimated cost, feasibility, expected benefit and stopping criteria. Request more compute when the evidence warrants it. The campaign is not divided into smaller runs to avoid approval.
- [ ] #2 Training data comes from mShogi's classical Chess engine (search evaluations, game outcomes or both) through MSH-55.2. No external engine is a teacher.
- [ ] #3 The first learned generation is trained and exported through MSH-55.3, with its identity and ancestry recorded.
- [ ] #4 An SPRT match at equal thinking time against the frozen classical Chess engine shows a statistically supported improvement. Equal-node results, tactical and blunder suites, search speed and training loss are recorded as diagnostics.
- [ ] #5 The qualified generation and the classical baseline are kept and retrievable for regression measurement.
- [ ] #6 The task notes record the commits compared, command, machine, result, cost and storage path of each run.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 contains the first reference estimate for bootstrap and formal qualification. Obtain John's decision on the revised proposal before launch. Freeze the classical executable for both roles, use data from MSH-55.2, train/export via MSH-55.3, and test the MSH-55.4 engine at equal clocks. Keep samples, checkpoints, and verified match pairs so budget pauses resume at the next unused seed or training step.

2026-12-03 (John): Let the evidence determine model capacity, corpus size and teacher search effort. The MSH-55.1 estimate is cost context for one possible configuration. Give it the same standing as other plausible configurations. Choose a different scale if the evidence supports it, including materially more compute if it offers a credible path to practical gains. No campaign budget has been approved.

2026-12-03 (John): Compare the original MSH-55.1 reference, the independent reviewer's $100–$150 campaign, and any better-supported configuration. The larger option is one coherent campaign with several million diverse positions, deeper mShogi teacher search, wider NNUE transformers or extra nonlinear layers, and promising models trained on the same reusable corpus. Choose CPU or GPU from measured cost efficiency. Consider formal qualification at 60+0.6 or longer, with controls chosen for practical equal-time play. Reuse generated data and checkpoints in later training. Evaluate whether more compute would help most with coverage, label quality, model capacity, or a more representative strength match. Present one evidence-led recommendation with feasibility, costs, and stopping criteria. $100–$150 is a range to consider, subject to a revised proposal and John's approval.
<!-- SECTION:NOTES:END -->
