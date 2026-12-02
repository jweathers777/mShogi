---
id: MSH-299
title: Classic versus Current Tenjiku Shogi Comparison
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-02T12:47:00Z'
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
Run a bounded benchmark pilot between rules-harmonized classic Tenjiku and frozen current classical Tenjiku under identical rules and equal thinking time. Assess Adams and Muller separately and establish feasibility of a larger comparison.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Freeze both source revisions, builds and settings and verify MSH-297 conformance evidence for both profiles at the selected revisions. Identify the original tag, interface-ready classic reference and harmonized revision. Prefer the accepted current classical baseline or a clearly identified later classical revision. Keep neural evaluation out of this comparison and results separate by profile.
- [ ] #2 Use the shared strength tool and preselected balanced opening pairs, both colors, actual charged thinking time, clocks, hash settings, hardware, concurrency and limits. Use equal time, not equal nodes or depth. Do not filter openings to accommodate known rule incompatibilities or select games by result.
- [ ] #3 Complete a small bounded pilot for each profile, preferably beginning with the established 60+1.5 control if feasible. Verify replay, completion, timing and cost. Retain all scheduled outcomes and causes. A rules or synchronization mismatch is a defect: stop affected games, keep evidence, fix or create a blocking task and rerun affected comparisons under a fixed method. Never score invalid games or silently replace moves.
- [ ] #4 Report wins/draws/losses, paired scores and uncertainty where estimable, timing, terminal causes and failures separately per profile. No public Elo claim or pooled result across profiles. Explain that this compares rules-harmonized historical implementations at equal time, including implementation speed, not the untouched historical engine or an isolated algorithm ablation.
- [ ] #5 Record commands, revisions, cost and evidence location under existing run-data rules. If a substantial campaign or formal qualification is justified, propose its time control, sample size, feasibility, cost and stopping rule for John's approval and create a follow-up task. Retain verified classic revisions as reusable pinned opponents. The pilot does not reopen the accepted classical baseline or block learned evaluation.
<!-- AC:END -->
