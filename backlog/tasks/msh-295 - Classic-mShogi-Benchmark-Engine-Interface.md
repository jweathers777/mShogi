---
id: MSH-295
title: Classic mShogi Benchmark Engine Interface
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-01T17:42:00Z'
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
Expose the classic C++ engine through a small machine-oriented executable linked directly to its engine library on classic-benchmark. Integrate it as an opt-in historical opponent in the existing game-independent strength harness, preserving the original rules at this stage and the original search and evaluation throughout.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Read the current runner and engine protocol; implement the smallest compatible subset for game/profile selection, new game/reset, position/history or move application, search and best-move response, diagnostics, stop/quit and state observation needed by the harness. Prefer direct protocol compatibility; use a thin shared adapter on main only for necessary differences. Do not parse the old interactive console or duplicate the match runner.
- [ ] #2 Reuse current clocks, process supervision, game scheduling, authoritative replay and reports. Provide exact compound-action encoding, explicit promotion and relevant state/history; define who applies each move to avoid double application. Design the boundary to accommodate both Tenjiku profiles later without implementing new rules here.
- [ ] #3 Implement comparable wall-clock thinking budgets using the existing search time controls or minimal isolated deadline/stop plumbing. Preserve original search algorithms, pruning, move ordering, evaluation, quiescence strategy and TT behavior. Do not invent a move, kill a search as a substitute for returning its result, add search techniques or tune parameters. If reliable timed play needs a substantive search behavior change, seek John's decision.
- [ ] #4 On unchanged historical-rule positions, compare fixed-depth observations against MSH-294 before and after the interface work, controlling settings and fresh state; investigate differences. Record a frozen interface-ready, rule-unchanged classic revision separately from later rules changes.
- [ ] #5 Test normal and failure paths: search/application, reset, invalid requests, malformed or missing replies, EOF, time limits, process death, watchdog and cleanup, state mismatch and score exclusion. Run applicable process CI and short end-to-end probes on both games where rules agree. Preserve diagnostics for real divergences; never silently replace a move or score a synchronization failure.
- [ ] #6 Document opt-in build/run commands, revision provenance and the historical-comparison exception to the no-independent-opponent program in the strength guides on main. Use MSH-294 cross-branch workflow. Do not merge classic code into main.
<!-- AC:END -->
