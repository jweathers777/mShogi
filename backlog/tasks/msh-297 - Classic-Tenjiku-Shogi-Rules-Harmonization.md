---
id: MSH-297
title: Classic Tenjiku Shogi Rules Harmonization
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-02T08:05:00Z'
labels:
  - tenjiku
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
ordinal: 281000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
On classic-benchmark, harmonize classic Tenjiku Shogi with both current ratified Adams and Muller profiles while retaining the historical search and evaluation techniques and parameters. Begin with whichever profile is closest to the historical implementation, then add the other with shared behavior where possible.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Compare original rules with both current profiles and independent fixtures, including setup, promotion, compound and area moves, igui, Fire Demon burns and suicide effects, ranked jumping generals, Heavenly Tetrarch, Lion Hawk and Free Eagle behavior, royal/bare-royal conditions and repetition. Record differences and minimal reproductions; choose implementation order from this evidence.
- [ ] #2 Correct rules-dependent move generation, validation, make/unmake, captures, state identity and terminal behavior throughout the classic search as needed. Provide explicit immutable Adams/Muller selection and preserve the original internal representation where possible. Do not change current product rules, create another profile, or restrict either engine's legal moves.
- [ ] #3 Preserve historical search algorithms, pruning, ordering, evaluation terms/weights, quiescence strategy and TT policy. Explain individually any strictly rule-required edits in search/eval files (e.g. interpreting a newly legal action or rule-dependent state). Do not tune, optimize or fix unrelated historical search defects without separate approval.
- [ ] #4 Establish equivalence for each profile using independent rules fixtures, perft, differential legal-action sets, successor-state and make/unmake checks, seeded full-history replays and terminal tests. Include multi-leg captures, incidental burns, promotions, profile-specific cases and relevant rules-sensitive search paths. Current ratified rules and independent fixtures govern, not the classic engine.
- [ ] #5 Verify lossless protocol translation and state synchronization in representative matches in both colors for each profile. Resolve known mismatches; do not accept systematic incompatible game exclusions, substitute moves or silently reinterpret actions. If full harmonization is blocked, record evidence and seek John's decision rather than waive a profile.
- [ ] #6 Compare fixed-depth observations on unaffected positions with the interface-ready classic reference where meaningful; explain legitimate rules-induced changes. Obtain independent review of the classic diff for rules correctness and preservation of search/evaluation. Run applicable tests and record verified classic commits and current rules references on main using the cross-branch workflow. Coordinate overlapping shared C++ changes with MSH-296 and recheck affected games after integration.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Classic branch claude/msh-297-classic-tenjiku (worktree in the session scratch directory, msh-297-classic); main branch claude/msh-297-classic-tenjiku-main.
2. Interface: diagram setup, effect listing (detailed board after each move, rights) and profile selection, so that fixtures and differential checks can run against the classic engine.
3. Rust differential tool (mshogi-runner): seeded walks comparing legal effect sets, successor states and terminal status per profile; fixture projection (geometry, constructed actions, perft, promotion, repetition, bare/royal rows).
4. Correct classic rules in Tenjiku-scoped code (TenjikuShogi, TenjikuBoard, Tenjiku piece types); touch shared Chu pieces only if needed and record overlaps with MSH-296.
5. Adapter: per-game/profile rules identity; fix origin-revisit encoding.
6. Linux Cloud Build verification, fixed-depth comparison with interface-v1, independent review, integrate, tag.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Checkpoint (claude, 2026-12-01). Claimed; no code yet. Differences found by reading the classic source (to be confirmed by the differential tool): (a) adapter route_squares counts the vacated origin as a capture, so an Area3 route through the origin is sent as 10n-10n-11m (MSH-295 refusal); (b) no pass routes (Lion, LHk, HF/SE step-return, Muller FEg, Area3 return); (c) ranked generals make quiet moves beyond jumped pieces (10m-10f); (d) repetition is a third-repeat draw/search score, not first-repeat prohibition; the hash has no side to move; TenjikuBoard passes height (16) as the piece-type count, so key components alias and read past the table for types >= 16 on 16p/15p; promoted and original pieces of one face hash alike (Ky-Lion = Lion); (e) ForcePromotion is unimplemented and the first-refusal right is missing; (f) Crown Prince is never tracked as royal; no simultaneous-loss draw, no bare-royal rule; (g) suicide uses burn zones before the move, so a captured enemy Demon still kills; (h) a dying moving Demon always burns (Adams only). Shared scratchpad: MSH-296 uses scratchpad/classic; this task uses scratchpad/msh-297-classic. Next: local build with a Boost header shim (development only), interface extensions, differential tool.

Checkpoint 2 (claude, 2026-12-01). Classic branch claude/msh-297-classic-tenjiku (scratchpad/msh-297-classic, local only): 71698a3 verification commands (setup/state/effects), 9618d9a rules harmonization, bef1646 interface profile selection; merged MSH-296 shared piece fix 66a9146. Main branch: tool crates/mshogi-runner/examples/classic_tenjiku_check.rs (random diagrams and seeded walks; effects, statuses, rights and successor states), adapter: origin revisit is no capture, Tenjiku zone-landing encoding, decode by exact text, rules identity per game (ClassicGame::rules). Local Mac build (Boost header stand-in in the scratchpad, not committed): 1000 random diagrams per profile and short walks show no difference. Baseline (historical rules) differences recorded in runs/msh-297/baseline-*. Next: long walks (repetition, bare), independent fixtures and perft, Linux Cloud Build with Boost, fixed-depth observations, docs, review.

Feasibility (Linux verification, one Cloud Build E2_HIGHCPU_8, not Batch): classic builds (default and -ansi -pedantic) and check_interface.py about 15 min; Rust build about 10 min; rules checks in parallel (fixtures, 3x5000 random diagrams and 4 walks of 6x300 plies per profile; local rates 1500 diagrams and 600 walk positions in about 1-3 min per process); protocol probes (each profile: current vs classic 2 pairs at 180+3 s, 60 steps; classic self-play 1 pair at 180+3 s, 80 steps; classic depth 1 about 2 s, so a game is at most 80 x 6 s = 8 min; 2 workers each) about 35 min. Projected about 75 min, about US$1.3. Submitted Cloud Build 1e7d94c5 (classic 1e832d3, main ebfb998).

Linux run 1 (Cloud Build 1e7d94c5, E2_HIGHCPU_8, ubuntu 24.04 pinned, g++ 13.3.0, Boost 1.83; classic 1e832d3, main ebfb998; rustc 1.99.1): default and -ansi -pedantic builds pass; mshogi-classic-engine SHA-256 1601d953...; check_interface ALL CHECKS PASSED (console = interface in 20 fixed-depth sessions incl. both Tenjiku profiles; Chu d1-d5 36/0, 109/20, 1486/41, 12957/11378, 61170/15001 = the 66a9146 reference, so Chu is unchanged; round trip Chu 6369, Adams 8474, Muller 7665 moves; Tenjiku depth 1 at the start now 1.2-1.5 s). Rules checks: fixtures 202 rows/410 assertions per profile 0 failed; 15000 random diagrams per profile and 8 walks (12,640 positions) no difference. Probes: Adams current vs classic 4 games (2 concluded, 1 step limit, 1 divergence), classic self-play 2 games concluded; Muller 4 match games + 2 self-play games without divergence. The Adams divergence (classic move 13l-10o, an area move through an occupied square) was a historical validation gap: the root's initial best move and quiescence used unvalidated area moves; classic 8c470c1 makes PostProcess return only valid moves (rules file); replay of the recorded game now decodes at depths 1-3. Cost so far about US$1.3 (one 75-min build). GCS gs://mshogi-experiments-216675633801/runs/msh-297/1e7d94c5-458a-4270-bfd5-60547d4e5890/. Next: Linux run 2 on the final revision, docs, review, merge MSH-296 when integrated.

Independent review (fresh subagent, given the classic and main diffs and the task): no reachable rules bug. Fixed on classic 43183bd: Tenjiku IsValid checks paths only for area movers (Chu static Lion::sLionCaptureRules could leak into a console Tenjiku game); the burn-free Fire Demon pass is a non-capture (no quiet pass in quiescence); console CanPromote applies rights; ZoneSquare checks 8 neighbours; interface setup refused after a search. Recorded, not changed: the historical search sees a mover's own loss (self-bare, a non-escaping bare move, own last royal lost) only through the opponent's next GameWon, and draws inside the tree are not scored (GameDrawn only at the root), as before for the historical draws; a fix needs a search change (MSH-296's WonBeforeMove hook would cover the bare case; to be considered when MSH-296 integrates); GUI destination lists (not built) omit mandatory-promotion squares; duplicate Soaring Eagle passes (historical). Differences now also recorded: VM/VSo type order swap (all Tenjiku positions differ from interface-v1 in material on 4 squares), Bishop General rank 0->1, Crown Prince rank 4, Tetrarch sideways rule.

Checkpoint 3: guide updated on main (2e33cd4; tag SHA placeholder TAG-SHA until integration), classic README 2262a33. Linux run 2 submitted: Cloud Build 71bba4f3 (classic 2262a33, main 2e33cd4), adds a replay of the run-1 divergence and a Chu current-vs-classic probe (Chu still historical) to confirm the exact-text decode. Next: integrate (classic fast-forward + tag classic-benchmark-tenjiku-v1, main), finalize.

Linux run 2 (Cloud Build 71bba4f3, classic 2262a33, main 2e33cd4): ALL CHECKS PASSED; Chu fixed depth unchanged; rules checks no difference (fixtures 0 failed, 15,000 random diagrams and 8 walks per profile); run-1 divergence replay decodes at depths 1-3; probes: Adams 4 match games (2 concluded, 1 step limit, 1 classic time loss at 180+3 under 10 concurrent games) and 2 self-play games, Muller 4 + 2, no divergence; Chu probe 4 games: 3 step limit, 1 historical Chu rules refusal (5e-3e, expected until MSH-296), no decode failure. Engine SHA-256 62cdd3a5... Fixed depth at the start now: Adams 6l-6k d1 70/63, d2 9m-9d 1531/10975, d3 6l-6k 10446/78570; Muller 3l-3k d1 74/63, d2 7m-7d+ 1706/16870, d3 3l-3k 11074/130542 (quiescence nodes fell from about 2,400 because the historical quiescence searched area captures through occupied squares). Timing: Tenjiku depth 1 is slower in mid-game (Linux up to about 4 s at ply 30; Mac 1.1 s against 0.7 s for the same position before the validity fix): without illegal area captures the root sort's quiescence cuts off less; 41bee12 makes the path test allocation-free (about 5 percent). Tree mode (exhaustive effects to depth 2 from the start): Adams 70 + 4,961 positions, no difference. Cost run 2 about US$1.3 (total about US$2.6).

Checkpoint 4: MSH-296 classic is on origin (e86df44, tag classic-benchmark-chu-v1). Classic branch merged it (a7dc74d; overlaps resolved: interface.cpp one Rules(game, profile) returning the Tenjiku profile ids, state/setup dispatched by game, perft and effects both kept; check_interface.py Chu profile plus both Tenjiku profiles; README both sections; Engine.cpp registration kept, no conflict). f34d440: Tenjiku overrides MSH-296's Game::WonBeforeMove with GameWon for the side to move, so the search sees a mover's own royal loss or self-bareness at once (review finding 2). Local checks on the merged tree: Tenjiku fixtures, random and walks no difference, run-1 replay decodes; Chu and Muller perft 2 errors 0. Next: merge origin/main when MSH-296 pushes main, final Linux check with both games, integrate, tag.

Checkpoint 5: coordinator ruling: no Tenjiku WonBeforeMove override, so classic 67b35de reverts f34d440 (tree equals the merge a7dc74d); the limitation stays documented. Main merged origin/main cd512b2 (97f6985): one ClassicGame::rules (Chu profile id, Tenjiku selected profile id); Tenjiku now also answers ClassicGame::state (tenjiku_state: side, status, every square with promotion right), so the adapter compares the complete Tenjiku state after new and each play; the check tool uses these helpers. Local checks on the merged trees: Tenjiku fixtures/random/walks no difference; Chu perft 1-3 36/1296/48315 errors 0, Chu fixtures and games 0 failures; adapter unit 5/5 and integration 10/10. Final Linux check submitted: Cloud Build 864f0c28 (classic 67b35de, main 97f6985): both games' rules checks, check_interface, probes.

AC1 order and reproductions: the historical engine was closest to Adams (its Free Eagle had the orthogonal jumps, its Tetrarch only diagonal lines, a dying moving Demon burned), so Adams is the default game (tenjikushogi) and the shared rules were written for it; Muller (tenjikushogi-muller) differs only in the four profile overrides (Free Eagle steps, Tetrarch vertical lines, dying-Demon burn, any nonroyal jumped-to victim). Minimal reproductions of the historical differences: the fixture rows that the historical engine fails (40 assertions Adams, 42 Muller: TEN-SETUP, TEN-MOVE-VM/VSo/FiD/VGn/HT/FEg, TEN-GENERAL-VICTIM-*, TEN-GENERAL-BLOCKER-CP, TEN-TETRARCH-SIDE-FOUR, TEN-TETRARCH-VERTICAL, TEN-FREE-EAGLE-DIAG-DOUBLE, TEN-BURN-DYING, TEN-BURN-MULTIPLE-DEMONS, TEN-BURN-SIMULTANEOUS-ROYALS, TEN-ZONE-INTERMEDIATE, TEN-PROMOTION-CONCRETE-VM/VSo, TEN-REFUSAL-CONCRETE-NEXT, TEN-REPETITION-CONCRETE, TEN-REPETITION-RIGHTS-CONCRETE, TEN-BARE-CONCRETE-*, TEN-ROYAL-PRINCE-SURVIVES-CONCRETE) and the setup lines of the baseline differential; outputs in gs://mshogi-experiments-216675633801/runs/msh-297/local-mac-checks.tgz (baseline-*.txt).
<!-- SECTION:NOTES:END -->
