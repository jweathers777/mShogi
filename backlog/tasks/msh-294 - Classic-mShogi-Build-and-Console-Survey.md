---
id: MSH-294
title: Classic mShogi Build and Console Survey
status: Ready
assignee: []
created_date: '2026-11-29T14:18:00Z'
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
Recover a reproducible headless build of the classic C++ mShogi engines at the legacy-cpp tag (941cd4dc37e6e6210d4f993c96a553753e228b19). Establish the actual console and search capabilities needed for historical Chu and Tenjiku comparisons without modifying the historical tag or changing playing behavior.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Build and run the classic console for both games from the pinned source on the intended measurement platform (Linux); record compiler, dependencies, commands, executable identity and selected search defaults. Avoid GUI dependencies where possible.
- [ ] #2 Document the console contract from source and observed behavior: game selection, prompts, move notation, search (which makes a move), opponent moves, board/history display, reset, result messages, EOF, and error handling.
- [ ] #3 Determine whether the classic engine supports a usable time limit internally, how it checks time, returns its best move and behaves before a completed iteration. Record any limits on depth, hash and cancellation; establish what minimal non-playing instrumentation is needed.
- [ ] #4 Keep build fixes and any proposed console-only instrumentation isolated, reproducible and reviewable; establish representative fixed-depth observations against the original build where feasible. Do not repair rules, evaluation or search strategy in the historical baseline. Escalate any required change to playing behavior as a separate owner decision.
- [ ] #5 Document the build and console observations for the adapter tasks; short local smoke tests cover both games.
<!-- AC:END -->
