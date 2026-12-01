---
id: MSH-294
title: Classic mShogi Benchmark Branch and Build
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-01T16:44:00Z'
labels:
  - tooling
  - chu
  - tenjiku
  - model:medium
  - effort:high
dependencies: []
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 278000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create the dedicated classic-benchmark branch from the untouched legacy-cpp tag (941cd4dc37e6e6210d4f993c96a553753e228b19). Recover a reproducible headless build and establish a historical behavior reference before interface or rule changes. This branch is an explicit exception to the usual main-based product workflow; it is a benchmark, not a second product.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Create and publish classic-benchmark from the pinned tag. Do not move the tag, merge main into the classic branch, merge classic source into main, or rewrite either history. Keep task claims, notes, current-side tooling and documentation on main; use classic-derived task branches/worktrees for C++ changes, integrate them into classic-benchmark and record the classic commit in the task. Coordinate concurrent classic changes and do not touch another agent's work.
- [ ] #2 Build and run the historical headless console for Chu and Tenjiku on Linux; record compiler, dependencies, flags, executable identity and selected historical search defaults. Avoid GUI dependencies where possible. Keep build fixes in identifiable commits and do not modernize search, evaluation, move ordering, transposition tables or internal board representations.
- [ ] #3 Record representative fixed-depth observations of the historical behavior for both games (positions or histories, options, legal moves, best move, score, nodes and PV where available). Establish a reproducible comparison with the build-fixed version; document any observations that cannot be reproduced and why. Add read-only instrumentation only if needed.
- [ ] #4 Investigate the actual search timing and stop mechanisms, including time units, completion and interruption behavior, best-move retention, depth and hash settings. Identify the minimum interface and timing work needed for MSH-295.
- [ ] #5 Publish the build-fixed, rule-unchanged revision and reproducible build instructions; keep it addressable independently of later work. Document the cross-branch workflow and preservation constraints in the benchmark guide on main. Any change to historical search or evaluation beyond the approved timing/interface and rule requirements needs John's approval.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Handover: the earlier worker @antigravity (Gemini) ran out of capacity after creating classic-benchmark (pushed at tag commit 941cd4d) and a probe build under runs/msh-294/probe. Claude (@claude) takes over MSH-294 and reuses that work after verifying it.
<!-- SECTION:NOTES:END -->
