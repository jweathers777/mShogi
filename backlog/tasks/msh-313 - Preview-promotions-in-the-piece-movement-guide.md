---
id: MSH-313
title: Preview promotions in the piece movement guide
status: In Progress
assignee:
  - '@codex'
created_date: '2026-12-31T20:57:00Z'
updated_date: '2026-12-31T20:58:00Z'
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
- [ ] #1 Selecting or inspecting a promotable board piece names its promotion even when it is blocked or outside the zone. Clicking the diagram previews the new name, artwork, movement, legend and notes with the same orientation and rules profile. Clicking again restores the current form.
- [ ] #2 The guide covers each available promotion in Chu, Tenjiku, Standard Shogi, Tori and Chess. It offers no further promotion for already promoted or non-promoting pieces, including Xiangqi.
- [ ] #3 The control is discoverable and keyboard accessible. A preview never changes the game, selection, route, markers or promotion choices. It resets on another selection or cancellation, and Escape still works.
- [ ] #4 The guide stays compact at 760×650. Check the interaction on a blocked Chu piece and special promoted forms, add regression tests and update the play guide.
<!-- AC:END -->
