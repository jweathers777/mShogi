---
id: MSH-296
title: Classic Chu Shogi Rules Harmonization
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-02T07:44:00Z'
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

Shared piece fix (coordinator ruling: MSH-296 owns it): classic 66a9146 on origin/classic-benchmark (fast-forward from c1b8511): Phoenix SouthEast(0, finish) (it stepped one square SE and could not jump two SE; explains MSH-295 refusals 7b-5d, 7c-5e, 12g-10i); Soaring Eagle and Horned Falcon gain capture-on-step-1-then-continue-to-empty. Check: scratch movement test, 20,000 random boards, Cloud Build 14767383 passes (fails on c1b8511). Fixed-depth start moves unchanged; nodes change slightly through ThreatensSquare ordering (Chu d3 1486/41, d4 12957/11378, d5 61170/15001; Tenjiku d3 6325/159425). GCS runs/msh-296/14767383-2901-4598-9f2a-8eb2f113d24f/.
Checkpoint: classic WIP 1c609f7 (ChuBoard rule state, ChuShogi rules, Game::MakeMove virtual, AlphaBetaMemory entry terminal check, interface rules/state/setup/perft/verify); main WIP 629de02 (classic.rs per-game rules + Chu state check, examples/classic_chu_check.rs). Local checks (macOS clang, Boost shim): perft 1-3 36/1296/48315 equal; 225 fixture roots, 0 failures; ~10,000 random diagrams x 16 plies and 60 seeded games, 0 failures.
Feasibility of the Linux check build (one Cloud Build, E2_HIGHCPU_8, no Batch): three classic builds plus check_interface and fixed-depth comparisons (~12 min, parallel with a Rust release build ~6 min), then perft 4, fixtures, 8x4000 diagrams x 20 plies and 8x40 games x 500 plies in parallel (~10 min), then Chu matches current vs classic 10+0.2 (4 pairs, 300 steps), fixed depth (2 pairs) and classic self-play (2 pairs, 400 steps), each game bounded by its clock (~10 min). Projected about 40 min, about US$0.70.

Linux check build e904a9d9 (classic 1c609f7, main 629de02; E2_HIGHCPU_8, 18 min, about US$0.30; ubuntu 24.04 pinned, g++ 13.3.0, Boost 1.83, rustc 1.99.1): ALL PASS. perft 1-4 from the start, classic distinct texts = current effect classes: 36, 1296, 48315, 1801639, unmake errors 0. Fixtures: 225 roots (24 without own root: record/consumer rows or references to covered rows), 336 positions, 0 failures. Random: 8x4000 diagrams x 20 plies (normal, Lion fights, endgames) and 8x40 games x 500 plies: 540,720 positions, 26.1 M legal moves compared, 508,400 plays, 22,005 verified searches (depth 1/2, every search move allowed), 0 failures; rule situations met: 4,541 protection, 29,262 obligation positions, 2,133 mate, 3,611 material, 7,874 royal-capture conclusions, 9,804 promotions, 2,548 double captures, 1,291 capture-returns, 110,612 quiet returns. check_interface: console = interface in 14 sessions, round trip Chu 6186/121, Tenjiku 8007/81, ALL CHECKS PASSED. -ansi -pedantic build compiles. End-to-end (tools.strength, both colors): current vs classic 10+0.2 4 pairs (7 concluded, 1 step limit), fixed depth 2 vs 50k nodes 2 pairs (3 concluded, 1 step limit), classic self-play 2 pairs 400 steps (1 concluded, 3 step limit); 2,537 classic turns, no divergence, no failure. Executables: mshogi-classic-engine 3c451f12..., mShogiConsole a705f915.... GCS gs://mshogi-experiments-216675633801/runs/msh-296/e904a9d9-267d-4ea2-a9eb-254a58fdac96/.
Fixed-depth comparison (ref = classic-benchmark-interface-v1, fix = 66a9146, chu = harmonized): Tenjiku chu = fix in all sessions (Chu changes do not touch Tenjiku). Chu start d1/d2 equal; d3 1486/41 (= fix); d4 12978/10895 (fix 12957/11378, ref 12964/11383); d5 61619/13955 (fix 61170/15001, ref 61282/15009); same best moves; mid sessions same moves (80/80, 21/21, 40/40). Attribution by local variants: with the side-to-move hash component disabled, interior nodes equal fix exactly; the remaining quiescence difference is the Lion-law validation of quiescence captures; the side component (a Lion pass is no longer a repetition) changes the rest. Promotion and terminal changes do not touch these sessions.

Independent review (fresh subagent, given the classic and main diffs, the task and the comparison): no rules defects; the port matches legal.rs and game.rs (promotion, Lion law and protection, royals, mate test order, material exception, must-vary indices/progress/responsibility, repetition key, root detection, ChuBoard make/unmake, ThreatensSquare = geometric defense for an occupied target). Findings and actions: (1) risk: the side-to-move hash component changes how the search sees passes (historically a Lion/Eagle/Falcon pass was a repetition scored about -5,000,000 for the passer, so the classic search never passed); kept, because C07 identity includes the side to move and AC #2 names rule-dependent state identity; recorded for John. (2) std::sort input changes only where the Lion law removes a capture; documented. (3) setup keeps the transposition tables of the process; documented in the interface header (searches after setup serve legality checks). (4) only AlphaBetaMemory searches have the WonBeforeMove test; documented (interface uses iter-deep). (5) slot invariance needs power-of-two table sizes up to 2^32; comment added. (6) GUI CanPromote ignored the C04 eligibility; fixed. (7) extra Random64 draws change Tenjiku keys only in a process that ran Chu first, which the interface refuses. (8) coverage notes accepted.
Classic commits regrouped (local, unpublished): ff34821 rules, 55753a0 interface (rules per game, state, setup, perft), 7d22198 read-only search move verification; same tree as the checked WIP plus the review fixes.
Coordination with MSH-297 (coordinator rulings): MSH-296 owns the shared piece fix (66a9146, integrated first); MSH-297 integrates its classic and main changes first; overlaps to resolve at merge: benchmark/interface.cpp (one dispatch by game for setup/state; Tenjiku rules reply moves into Rules(game, profile)), check_interface.py (only the Chu PROFILE entry), Engine.cpp (keep tenjikushogi-muller), classic.rs (one ClassicGame::rules mechanism; Chu = chu::PROFILE_ID; exact-text decode and route_squares origin rule to confirm for Chu); after the merge rerun the MSH-297 Tenjiku checks. No Tenjiku WonBeforeMove override in this task.

AC #1 differences with reproductions (classic-benchmark-interface-v1 unless noted): Phoenix SE jump was a one-square step (scratch movement test on c1b8511: Ph at 9i classic 9i-8j, current 9i-7k; MSH-295 refusals 7b-5d, 7c-5e, 12g-10i). Soaring Eagle/Horned Falcon lacked capture-then-continue (HF 8g: current 8g-8f-8e missing; SE 10h: 10h-11i-12j missing). Promotion: quiet moves inside or out of the zone could promote (MSH-295 classic choice 12k-12l+). Prince never royal: GameWon reads mpCrownPrinces, which only Reset writes (0), so King capture won with a Prince left. GameDrawn: draw at the fourth occurrence and with two bare kings. No material award, no next-turn Lion protection, no must-vary. Lion law: only Lion victims flagged by the Lion generator; GetNextCapture never validated (quiescence searched defended distance-2 Lion captures); IsValid treated a second-leg Lion next to the origin after a Pawn/GB as distance two; no defense test after the move; defenders included captured pieces at their stale squares. Identity: board hash without side to move (a Lion pass returns the parent key, DoSearch scores REPETITION_SCORE), without protection, promoted Gold keyed as Rook.
Integration order changed by the coordinator: MSH-296 integrates first; MSH-297 merges after it. Tag candidate e86df44 = 7d22198 (checked) + README section. Final check build fb9e553d on 7d22198/main b4d6119 running.
<!-- SECTION:NOTES:END -->
