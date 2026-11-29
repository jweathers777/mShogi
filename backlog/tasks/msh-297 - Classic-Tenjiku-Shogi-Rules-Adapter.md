---
id: MSH-297
title: Classic Tenjiku Shogi Rules Adapter
status: Ready
assignee: []
created_date: '2026-11-29T14:18:00Z'
labels:
  - tenjiku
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
ordinal: 281000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Determine how the classic Tenjiku implementation relates to the current Adams and Muller profiles and implement the game-specific classic adapter. Establish a defensible comparison scope without assuming that either current profile matches the historical game.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Compare the classic source and observed transitions with both current Tenjiku profiles. Cover initial setup, promotion, compound and area moves, igui, Fire Demon burns and suicide effects, ranked jumping generals, Heavenly Tetrarch, Lion Hawk and Free Eagle behavior, royal/bare-royal conditions and repetition. Record the observed differences with minimal reproducible fixtures or histories.
- [ ] #2 Identify the closest compatible profile(s), explaining residual differences; if neither matches, document that explicitly. Do not create a new product rules profile or change an existing one without John's approval.
- [ ] #3 Translate equivalent moves and all relevant state losslessly and verify synchronization after setup and each applied move, including multi-leg captures, incidental burns, promotions and terminal state. Use minimal read-only legacy instrumentation if necessary.
- [ ] #4 Stop incompatible games at the first evidenced divergence, preserving transcripts and canonical replay. Do not count such games as scored results, substitute moves, suppress legal moves or patch the historical rules to make a comparison appear compatible.
- [ ] #5 Test normal and exceptional actions, both profiles where applicable, both color assignments, and negative controls for established incompatibilities. Document the supported comparison scope and unresolved rule choices.
<!-- AC:END -->
