---
id: MSH-279
title: Unify Square-Board Rendering
status: Done
assignee:
  - '@codex'
created_date: '2026-11-27T12:34:00Z'
updated_date: '2026-11-28T22:22:00Z'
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
- [x] #1 Common square-grid geometry, rendering, and interaction presentation use one implementation wherever practical.
- [x] #2 Piece artwork, hand trays, and board geometry are independently composable.
- [x] #3 Standard Shogi and Tori retain hand trays and drop interactions. Chess, Chu, and Tenjiku retain their appropriate presentation. Xiangqi retains intersection geometry.
- [x] #4 Preserve approved appearance, keyboard navigation, movement inspection, promotion, and compound-action behavior across all games.
- [x] #5 Verify frontend behavior and appearance at supported window sizes.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Use one square grid and choice controller for all five square-board games and the verification fixture. Compose the selected artwork and hand trays in the product frame. Preserve the three square-board layouts and the Xiangqi intersection renderer. Check behavior, compare browser renders against the claim commit at the supported sizes, and get a fresh review.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Use the refreshed Tenjiku analysis and engine-play snapshots from MSH-289 as the starting point for frontend verification. Consolidate square-board presentation before MSH-282 migrates the surviving components to generated wire types.

Checkpoint on codex/msh-279-square-board. The five square-board games use one grid. Hand trays and tile artwork compose in the product frame. Strict TypeScript and the production build pass. All 27 Chromium screenshots match the claim commit at 760 × 650, 1180 × 820 and 960 × 1000, including four refreshed Tenjiku fixtures. Next: fresh review, shared checks and integration.

Fresh review found a route badge behind the Standard Shogi promotion dialog. Restored the original presentation and added an assertion to the existing promotion test. Chromium verified the dialog against the claim at all three sizes and played eight keyboard or pointer scenarios using fixture-backed desktop IPC. The shared frontend gate passed on the corrected code. No cloud jobs or cost.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Chess, Standard Shogi, Tori, Chu and Tenjiku now use one square grid. Piece artwork and hand trays compose separately, and Xiangqi keeps its intersection board. Strict TypeScript, all 578 frontend tests, both frontend builds and the fresh review passed. Thirty Chromium screenshots matched the baseline across three supported sizes. Next is MSH-281.
<!-- SECTION:FINAL_SUMMARY:END -->
