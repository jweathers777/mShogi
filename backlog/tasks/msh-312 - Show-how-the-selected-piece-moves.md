---
id: MSH-312
title: Show how the selected piece moves
status: Done
assignee:
  - '@codex'
created_date: '2026-12-31T20:05:00Z'
updated_date: '2026-12-31T20:14:00Z'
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
- [x] #1 Selecting or inspecting a board piece in any of the six games shows its name and a clear off-board diagram of its movement, even with no available destinations. The diagram reflects its current form, side and board orientation.
- [x] #2 The guide distinguishes steps, long moves, jumps and special moves where applicable. Short readable explanations cover behavior that the diagram alone cannot convey, consistent with the adopted rules.
- [x] #3 Existing legal and read-only markers, status, keyboard selection, Escape, capture and compound actions still work. The guide follows changes of selection and clears with it.
- [x] #4 The whole board remains visible at the minimum desktop size. Verify layout and interaction, including a blocked Chu opening piece, and add regression coverage and user documentation.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Read the selected square from the shared choice controller and display its guide at the top of the sidebar.
2. Use the adopted Chu and Tenjiku piece tables, current faces and board orientation. Add movement descriptions for the other four games and profile-specific special actions.
3. Test selection, diagrams, special pieces, orientation and clearing. Inspect the minimum-window layout, update the desktop guide and run the selected checks.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented the sidebar guide on codex/msh-312-movement-guide. Verified the production frontend with a Rust-generated Chu opening and the Tenjiku Lion Hawk. At 760×650 the entire board and guide fit, including after scrolling to Moves. The blocked 12l Lance had zero destinations, retained keyboard focus and cleared with Escape. Next: run final checks and integrate.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
All six games now show a selected board piece’s general movement in the sidebar, including blocked pieces and promoted forms. Each diagram matches the board orientation and chosen profile. Position-specific highlights and action selection still use the shared controller. Documented the controls in desktop/README.md. The production build, wire and TypeScript checks, all 582 frontend tests, Backlog doctor and browser checks at 760×650 and 1060×840 passed.
<!-- SECTION:FINAL_SUMMARY:END -->
