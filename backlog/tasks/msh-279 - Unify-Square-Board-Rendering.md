---
id: MSH-279
title: Unify Square-Board Rendering
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-27T12:34:00Z'
updated_date: '2026-11-28T22:14:00Z'
labels:
  - technical-debt
  - model:large
  - effort:high
dependencies: []
documentation:
  - docs/design.md
  - desktop/README.md
priority: medium
ordinal: 250600
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow up MSH-239 and MSH-264 by evaluating duplication among Board, SquareBoard, and ShogiBoard. Share rendering and interaction behavior where it is practical.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Common square-grid geometry, rendering, and interaction presentation use one implementation wherever practical.
- [ ] #2 Piece artwork, hand trays, and board geometry are independently composable.
- [ ] #3 Standard Shogi and Tori retain hand trays and drop interactions. Chess, Chu, and Tenjiku retain their appropriate presentation. Xiangqi retains intersection geometry.
- [ ] #4 Preserve approved appearance, keyboard navigation, movement inspection, promotion, and compound-action behavior across all games.
- [ ] #5 Verify frontend behavior and appearance at supported window sizes.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Use the refreshed Tenjiku analysis and engine-play snapshots from MSH-289 as the starting point for frontend verification. Consolidate square-board presentation before MSH-282 migrates the surviving components to generated wire types.
<!-- SECTION:NOTES:END -->
