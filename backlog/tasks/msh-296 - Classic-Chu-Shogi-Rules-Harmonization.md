---
id: MSH-296
title: Classic Chu Shogi Rules Harmonization
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-01T21:42:00Z'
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

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Classic side (branch claude/msh-296-classic-chu from classic-benchmark, own worktree): read the Chu rules code (ChuShogi, Lion/Kylin/Phoenix/SE/HF and other Chu piece types, MoveGenerator promotions, Board make/unmake, GameWon/GameDrawn, repetition) against the ratified profile mshogi.chu.jcsa2019.v1; record each difference with a reproduction.
2. Correct the differences game-scoped where possible: ChuShogi::PostProcess for promotion eligibility, Lion law and Lion protection; Chu board subclass for protection state and identity in make/unmake; ChuShogi GameWon/GameDrawn for royals (Prince), material award and no automatic draws; must-vary admission at the search root; piece movement fixes in the piece types. Search/eval edits only where rules need them, each explained.
3. Interface: rules identity per game/profile (chu replies the profile id), state reply with piece identity and Lion protection, perft command.
4. Main side (branch claude/msh-296-chu-harness): classic.rs per-game rules identity and Chu state check; differential tool that compares classic and current legal-action sets (effect classes), boards, perft and seeded replays.
5. Checks on Cloud Build (Linux, real Boost): differential sets, perft, replays, round trip, fixed-depth comparison against classic-benchmark-interface-v1, short end-to-end matches in both colors; independent review; Tenjiku interface checks after merging MSH-297 changes.
6. Integrate classic-benchmark (merge, tag classic-benchmark-chu-v1) and main; docs; final summary; clean up.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Checkpoint (claude, 2026-12-01): claimed (d86983b). Branches: main-side claude/msh-296-chu-harness (worktree .claude/worktrees/agent-ab1b4d863e7e18c19), classic claude/msh-296-classic-chu (worktree in session scratchpad/classic). Local quick builds of classic use a private dynamic_bitset shim (not committed); reference builds use Cloud Build. Differences found by reading so far: (a) promotion: classic allows a quiet move inside the zone and a quiet departure (MSH-295 12k-12l+); (b) Prince is never royal (mpCrownPrinces never set), so King capture wins although a Prince remains; (c) GameDrawn: automatic draw at the fourth occurrence and with two bare kings, the profile has neither; (d) no material award (C08); (e) Lion law: second-leg capture of an adjacent Lion after a Pawn/GB is validated as distance 2; defense is not checked in the final position (hidden defender behind the first victim); no next-turn protection after a non-Lion takes a Lion (C05.4); quiescence (GetNextCapture) does not validate Lion captures at all; (f) must-vary (C07) is absent; (g) repetition/TT identity: hash has no side to move (a Lion pass is a repetition in search), no Lion protection, and no origin identity for promoted faces; (h) Phoenix/Kirin jumps (MSH-295 7b-5d, 7c-5e, 12g-10i) not yet located.
<!-- SECTION:NOTES:END -->
