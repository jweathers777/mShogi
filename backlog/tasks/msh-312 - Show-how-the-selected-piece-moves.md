---
id: MSH-312
title: Show how the selected piece moves
status: In Progress
assignee:
  - '@codex'
created_date: '2026-12-31T20:05:00Z'
updated_date: '2026-12-31T20:06:00Z'
labels:
  - model:large
  - effort:high
dependencies: []
documentation:
  - docs/design.md
priority: high
type: enhancement
ordinal: 313000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A player learning a game needs to see how a piece can move even if other pieces block every path, as often happens at the start of Chu Shogi. Show the general movement pattern off the board alongside the existing position-specific highlights.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Selecting or inspecting a board piece in any of the six games shows its name and a clear off-board diagram of its movement, even with no available destinations. The diagram reflects its current form, side and board orientation.
- [ ] #2 The guide distinguishes steps, long moves, jumps and special moves where applicable. Short readable explanations cover behavior that the diagram alone cannot convey, consistent with the adopted rules.
- [ ] #3 Existing legal and read-only markers, status, keyboard selection, Escape, capture and compound actions still work. The guide follows changes of selection and clears with it.
- [ ] #4 The whole board remains visible at the minimum desktop size. Verify layout and interaction, including a blocked Chu opening piece, and add regression coverage and user documentation.
<!-- AC:END -->
