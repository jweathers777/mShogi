---
id: MSH-301
title: Classic Engine Time-Odds Curve
status: In Progress
assignee:
  - '@claude'
created_date: '2026-12-02T17:14:00Z'
updated_date: '2026-12-02T17:15:00Z'
labels:
  - strength
  - chu
  - tenjiku
  - model:large
  - effort:high
dependencies:
  - MSH-298
  - MSH-299
documentation:
  - docs/m5/classic-benchmark.md
  - docs/m5/strength-harness.md
priority: low
ordinal: 285000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The equal-time pilots MSH-298 (Chu, current engine 63-0) and MSH-299 (Tenjiku, Adams 28-0-4 and Muller 26-0-4) show that the current engines are much stronger than the rules-harmonized classic engines, but not by how much. John asked for the size of the gap as a thinking-time factor: how much more time the classic engine needs to compete. This is an opt-in historical measurement. It is not a gate and does not reopen the accepted baselines.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Use the frozen pilot opponents and methods of MSH-298 and MSH-299 (classic-benchmark-chu-v1 and classic-benchmark-tenjiku-v1 executables pinned by SHA-256, the same current revisions, openings, controls, machine type and concurrency). Give only the classic engine 2x, 4x and 8x its clock, with 16 opening pairs in both colors per factor, for Chu, Tenjiku Adams and Tenjiku Muller separately
- [ ] #2 Write a feasibility check before play: every game fits its clock, ply, game-wall and job limits at 8x, with a projected cost. Stay within US$10, and confirm afterwards that all jobs, VMs and disks are deleted
- [ ] #3 Keep every scheduled game and its cause. No opening filtering, no score-based selection and no early stop. A rules or synchronization mismatch is a defect: stop the affected games, keep the evidence and report it
- [ ] #4 Report, per game and profile, W/D/L, paired scores with uncertainty, and timing for each factor, with the equal-time pilot as the 1x point. Estimate the factor at which the classic engine would score 50%, or state that it lies beyond 8x. No pooled result and no public Elo claim
- [ ] #5 Record commands, revisions, cost and the GCS path in the task. Add the result and method to docs/m5/classic-benchmark.md
<!-- AC:END -->
