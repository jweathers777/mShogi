---
id: MSH-313
title: Preview promotions in the piece movement guide
status: Done
assignee:
  - '@codex'
created_date: '2026-12-31T20:57:00Z'
updated_date: '2026-12-31T21:05:00Z'
labels:
  - model:large
  - effort:high
dependencies: []
documentation:
  - docs/design.md
priority: high
type: enhancement
ordinal: 314000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
When learning Chu Shogi and the other games, a player needs to see what a piece becomes and how it moves after promotion. Extend the existing off-board guide from MSH-312 so the player can compare both forms in the same space before deciding on a move.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Selecting or inspecting a promotable board piece names its promotion even when it is blocked or outside the zone. Clicking the diagram previews the new name, artwork, movement, legend and notes with the same orientation and rules profile. Clicking again restores the current form.
- [x] #2 The guide covers each available promotion in Chu, Tenjiku, Standard Shogi, Tori and Chess. It offers no further promotion for already promoted or non-promoting pieces, including Xiangqi.
- [x] #3 The control is discoverable and keyboard accessible. A preview never changes the game, selection, route, markers or promotion choices. It resets on another selection or cancellation, and Escape still works.
- [x] #4 The guide stays compact at 760×650. Check the interaction on a blocked Chu piece and special promoted forms, add regression tests and update the play guide.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Read the selected piece’s base identity and use the adopted promotion tables to build preview artwork and movement from the same guide as the current face.
2. Add a labeled flip button to the diagram and a four-choice preview selector for Chess pawns. Keep preview state in the card, clear it with selection, and return Escape to the board controller.
3. Test promotion coverage, profile differences, read-only and playable interactions, layout at 760×650, and document the controls.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented the diagram flip and Chess selector on codex/msh-313-promotion-preview. At 760×650, verified the blocked Chu Lance, Muller Free Eagle, and Chess Knight previews in the production frontend. Checked unchanged board markers, no game commands, keyboard and pointer Escape, and the movement description on the button in the browser accessibility tree. Next: final checks and integration.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The diagram flips between the selected piece and its promotion, including the promoted tile, movement and special notes. Chess pawns can preview all four choices. Verified a blocked Chu opening Lance, both Tenjiku profiles, a partial Lion route, and the separate Chess promotion dialog. At 760×650 the board and preview fit. Pointer, keyboard and accessibility-tree checks passed. The production build, wire and TypeScript checks, all 586 frontend tests, and Backlog doctor passed.
<!-- SECTION:FINAL_SUMMARY:END -->
