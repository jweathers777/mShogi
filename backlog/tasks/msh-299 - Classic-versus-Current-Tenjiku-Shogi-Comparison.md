---
id: MSH-299
title: Classic versus Current Tenjiku Shogi Comparison
status: Ready
assignee: []
created_date: '2026-11-29T14:18:00Z'
labels:
  - tenjiku
  - strength
  - model:large
  - effort:high
dependencies:
  - MSH-297
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 283000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Run a bounded historical comparison pilot between classic Tenjiku and frozen current classical Tenjiku using the compatibility findings. Determine whether a larger strength comparison is meaningful at equal thinking time.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Freeze both source revisions, builds and settings, identifying the accepted current classical baseline or later classical revision. Select the compatible Adams and/or Muller profile(s) using MSH-297 findings before seeing game results; keep profile results separate.
- [ ] #2 Use the shared strength tool and preselected balanced opening pairs, screened only for legality and compatibility before results are seen. Record exclusions, both colors, actual charged thinking time, clocks, hash settings, hardware, concurrency and limits. Use equal time, not equal nodes or depth.
- [ ] #3 Complete a small bounded pilot with both engines playing each color for each supported profile, preferably beginning with the established 60+1.5 control if feasible. Verify replay, completion, timing and cost. Retain all scheduled outcomes and causes; if neither profile permits a meaningful synchronized match, report the evidence and do not manufacture a result.
- [ ] #4 Report wins/draws/losses, paired scores and uncertainty where estimable, timing, terminal causes, rule-divergence rates and other failures separately for each profile. Report compatibility attrition and possible selection bias; no public Elo claim or pooled result across incompatible profiles.
- [ ] #5 Record commands, revisions, cost and evidence location under existing run-data rules. If a substantial campaign or formal qualification is justified, propose its time control, sample size, feasibility, cost and stopping rule for John's approval and create a follow-up task. The pilot does not reopen the accepted classical baseline or block learned evaluation.
<!-- AC:END -->
