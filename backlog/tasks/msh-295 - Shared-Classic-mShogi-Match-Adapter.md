---
id: MSH-295
title: Shared Classic mShogi Match Adapter
status: Ready
assignee: []
created_date: '2026-11-29T14:18:00Z'
labels:
  - tooling
  - harness
  - model:large
  - effort:high
dependencies:
  - MSH-294
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 279000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Integrate classic mShogi as an opt-in historical opponent in the existing game-independent strength harness. Implement one shared console transport and lifecycle adapter, with game-specific state and move translation supplied by the Chu and Tenjiku tasks.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Reuse the current runner, game-independent strength CLI, clocks, opening scheduling, authoritative replay, evidence and process supervision. No separate match runner, product compatibility layer or GUI integration.
- [ ] #2 Handle prompts without relying on newline termination, banners, multiline output, search-and-apply, synchronization, reset, exact command selection, bounded waits, EOF, malformed output, crashes and process cleanup. Never submit the classic engine's own move to it twice.
- [ ] #3 Expose comparable wall-clock thinking budgets through a verified existing time control or the smallest isolated console/search-control shim that does not alter playing logic. Charge relevant transport cost under the existing clock policy. Do not implement fake timing by killing a search and inventing a move, or compare equal depths or nodes as if they were equal time. If comparable timed play cannot be established, report the blocker and seek approval for any behavior-changing alternative.
- [ ] #4 Provide a shared interface for exact move/state translation, synchronization checks and a distinct, evidenced rules-incompatibility stop. Preserve raw transcripts, canonical move history and first divergence; keep adapter errors, engine defects, genuine time forfeits and rules mismatches distinguishable under existing runner policy. Do not turn incompatibilities into wins, losses or draws.
- [ ] #5 Tests exercise normal and failure paths, including a rejected opponent move, malformed or missing reply, process death, watchdog and cleanup, state mismatch and score exclusion. Verify applicable process CI and document the opt-in commands.
<!-- AC:END -->
