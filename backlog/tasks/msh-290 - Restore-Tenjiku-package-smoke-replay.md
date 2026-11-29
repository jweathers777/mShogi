---
id: MSH-290
title: Restore Tenjiku package smoke replay
status: Done
assignee:
  - '@codex'
created_date: '2026-11-28T21:07:00Z'
updated_date: '2026-11-29T08:29:00Z'
labels:
  - model:small
  - effort:low
dependencies: []
references:
  - desktop/scripts/package-smoke.py
  - crates/mshogi-desktop-session/examples/write_tenjiku_gui_fixtures.rs
type: bug
ordinal: 267000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A macOS build at 80149a4 produced valid engine-turn and analysis replies for both Tenjiku profiles. The package smoke replay panics in write_tenjiku_gui_fixtures because it reads result.action, while the current protocol returns the complete move in result.choice.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The normal macOS package passes desktop/scripts/package-smoke.py end to end.
- [x] #2 For both Tenjiku profiles, the replay checks the returned choice against the principal variation and confirms the expected Sente royal capture through the public game rules.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Correct replay choice handling and verify both profiles against the principal variation and public rules. 2. Run the macOS package smoke and required checks, then integrate.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Replay now reads choice for the PV comparison and output. Next: run macOS package CI and shared checks, then integrate. Branch: codex/msh-290-smoke-replay.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Corrected package replay to read the complete choice returned by the current protocol. macOS package CI passed the smoke replay for both profiles, including PV and public-rules Sente royal-capture checks. Shared Rust format, lint and workspace tests passed; frontend check and 578 tests passed. Next: MSH-291.
<!-- SECTION:FINAL_SUMMARY:END -->
