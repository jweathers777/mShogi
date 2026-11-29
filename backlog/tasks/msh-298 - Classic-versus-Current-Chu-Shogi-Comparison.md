---
id: MSH-298
title: Classic versus Current Chu Shogi Comparison
status: Ready
assignee: []
created_date: '2026-11-29T14:18:00Z'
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
Run a bounded historical comparison pilot between the classic Chu engine and a frozen current classical Chu engine. Determine whether a larger strength comparison is meaningful, and provide initial evidence of their relative play at equal thinking time.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Freeze both source revisions, executable builds and settings. Prefer the accepted current classical baseline or a clearly identified later classical revision; do not mix neural evaluation into this comparison.
- [ ] #2 Use the shared strength tool and preselected balanced opening pairs, screened only for legality and compatibility before results are seen. Record excluded openings and reasons, both colors, actual charged thinking time, clocks, hash settings, hardware, concurrency and limits. Use equal time, not equal nodes or depth.
- [ ] #3 Complete a small bounded pilot with both engines playing each color, preferably using the existing Chu clock calibration. Establish end-to-end replay, completion and cost feasibility; retain all scheduled outcomes, including incomplete games and causes.
- [ ] #4 Report wins/draws/losses, paired scores and uncertainty where estimable, timing, terminal causes and the frequency and nature of rule divergence and other failures. Report compatibility attrition and selection bias explicitly; any relative strength estimate is conditional on the comparable games, not a public Elo rating. If too few games are comparable, report that rather than a misleading estimate.
- [ ] #5 Record commands, revisions, cost and evidence location under the existing run-data rules. If a substantial campaign or formal strength qualification is justified, propose the time control, sample size, feasibility, cost and stopping rule for John's approval and create a follow-up task. The pilot itself does not reopen the accepted classical baseline or block learned evaluation.
<!-- AC:END -->
