---
id: MSH-298
title: Classic versus Current Chu Shogi Comparison
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-02T08:02:00Z'
labels:
  - chu
  - strength
  - model:large
  - effort:high
dependencies:
  - MSH-296
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 282000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Run a bounded benchmark pilot between the rules-harmonized classic Chu engine and a frozen current classical Chu engine at equal thinking time. Establish initial evidence of their relative playing strength and feasibility of a larger comparison.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Freeze both source revisions, rules profile, executable builds and settings; verify MSH-296 conformance evidence for the selected revisions. Identify the original tag, interface-ready classic reference and harmonized classic revision. Prefer the accepted current classical baseline or a clearly identified later classical revision; do not mix neural evaluation into this comparison.
- [ ] #2 Use the shared strength tool and preselected balanced opening pairs, both colors, actual charged thinking time, clocks, hash settings, hardware, concurrency and limits. Use equal time, not equal nodes or depth. Do not filter openings to accommodate known rule incompatibilities or select games by result.
- [ ] #3 Complete a small bounded pilot, preferably using the existing Chu clock calibration. Verify end-to-end replay, completion and cost feasibility; retain all scheduled outcomes and causes. A rules or synchronization mismatch is a defect: stop affected games, keep evidence, fix or create a blocking task and rerun affected comparisons under a fixed method. Do not score invalid games or silently replace moves.
- [ ] #4 Report wins/draws/losses, paired scores and uncertainty where estimable, timing, terminal causes and other failures. Do not claim a public Elo rating. Explain that this compares rules-harmonized historical search/evaluation implementations at equal time, including implementation speed, not an exact replay of the untouched historical engine or an isolated algorithm ablation.
- [ ] #5 Record commands, revisions, cost and evidence location under existing run-data rules. If a substantial campaign or formal strength qualification is justified, propose the time control, sample size, feasibility, cost and stopping rule for John's approval and create a follow-up task. Retain the verified classic revision as a reusable pinned opponent. The pilot does not reopen the accepted classical baseline or block learned evaluation.
<!-- AC:END -->
