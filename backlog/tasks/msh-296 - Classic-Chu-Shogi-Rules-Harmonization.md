---
id: MSH-296
title: Classic Chu Shogi Rules Harmonization
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-01T19:00:00Z'
labels:
  - chu
  - rules
  - harness
  - model:large
  - effort:xhigh
dependencies:
  - MSH-294
  - MSH-295
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 280000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
On classic-benchmark, correct the original Chu Shogi rules implementation to conform to the current ratified Chu profile. Make the historical search and evaluation usable under the same game rules as the current engine; do not improve their techniques or tune their parameters.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Compare the classic rules and transitions against the ratified current profile and independent fixtures, including setup, piece movement, promotion, Lion compound moves, igui, Lion capture restrictions and history, royal status, repetition and terminal conditions. Record actual differences and reproductions before correcting them.
- [ ] #2 Correct all established rule differences in classic C++ including rules-dependent generation, validation, make/unmake, captures and terminal handling used inside the search, not just protocol or root admission. Preserve existing board representation, search algorithms, pruning, move ordering, evaluation terms and weights, quiescence strategy and TT policy. Any edits in search/eval files must be strictly necessary for correct rules semantics (including rule-dependent state identity); explain them individually. Do not tune, optimize or fix unrelated historical search defects without separate approval.
- [ ] #3 Use current independent rules fixtures, perft and differential legal-action sets, successor-state and make/unmake checks, randomized seeded full-history replays and terminal tests to establish equivalence. Cover ordinary and compound moves, promotion and history-dependent rules, including relevant rules-sensitive search paths. The current ratified rules and independent fixtures govern; the classic engine is not an oracle.
- [ ] #4 Verify lossless protocol translation and synchronization of relevant state after every applied move in representative matches in both colors. Keep all mismatches as defects to resolve, not accepted exclusions or alternate rules. Never suppress legal moves or replace selected moves.
- [ ] #5 Compare fixed-depth observations on unaffected positions with the interface-ready classic reference where meaningful; explain legitimate rules-induced changes. Obtain an independent review of the classic diff for rules correctness and preservation of search/evaluation. Run applicable tests and record the verified classic commit and current rules reference on main using the cross-branch workflow. Unresolved substantive rule or search changes require John's decision.
<!-- AC:END -->
