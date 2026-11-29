---
id: MSH-296
title: Classic Chu Shogi Rules Adapter
status: Ready
assignee: []
created_date: '2026-11-29T14:18:00Z'
labels:
  - chu
  - rules
  - harness
  - model:large
  - effort:xhigh
dependencies:
  - MSH-294
  - MSH-295
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 280000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Map classic Chu Shogi to the current ratified Chu rules and implement the game-specific part of the shared classic adapter. Preserve equivalent moves and detect incompatible play rather than concealing historical rules differences.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Compare the classic source and observed behavior against the current Chu rules profile, including initial setup, coordinates, piece identity and promotion, Lion compound moves, capture-and-return (igui), Lion capture restrictions and history, royal status, repetition and terminal conditions. Record actual agreements and divergences with minimal reproducible positions or histories.
- [ ] #2 Translate equivalent moves and state losslessly in both directions. Check synchronization from available board/history evidence after setup and each applied move, including effects not represented by source and destination alone. Use minimal read-only legacy instrumentation if necessary.
- [ ] #3 Replay representative ordinary and compound actions and selected openings in both color assignments. Distinguish representational differences from unsupported actions, conflicting transition results, premature terminal claims and legacy defects.
- [ ] #4 When a genuine rule mismatch prevents continued synchronized play, stop at the first divergence with an explicit unscored classification and reproducible evidence; do not skip, replace or reinterpret a selected move, restrict the current engine's legal moves, or alter either engine's rules.
- [ ] #5 Add focused compatibility fixtures and adapter tests, including a verified compatible sequence and negative controls for each established incompatibility. Document the supported Chu comparison scope and any unresolved rule choices for John.
<!-- AC:END -->
