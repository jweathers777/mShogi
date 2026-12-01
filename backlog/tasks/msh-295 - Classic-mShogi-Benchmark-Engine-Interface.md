---
id: MSH-295
title: Classic mShogi Benchmark Engine Interface
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-01T18:51:00Z'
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
- [x] #1 Read the current runner and engine protocol; implement the smallest compatible subset for game/profile selection, new game/reset, position/history or move application, search and best-move response, diagnostics, stop/quit and state observation needed by the harness. Prefer direct protocol compatibility; use a thin shared adapter on main only for necessary differences. Do not parse the old interactive console or duplicate the match runner.
- [x] #2 Reuse current clocks, process supervision, game scheduling, authoritative replay and reports. Provide exact compound-action encoding, explicit promotion and relevant state/history; define who applies each move to avoid double application. Design the boundary to accommodate both Tenjiku profiles later without implementing new rules here.
- [x] #3 Implement comparable wall-clock thinking budgets using the existing search time controls or minimal isolated deadline/stop plumbing. Preserve original search algorithms, pruning, move ordering, evaluation, quiescence strategy and TT behavior. Do not invent a move, kill a search as a substitute for returning its result, add search techniques or tune parameters. If reliable timed play needs a substantive search behavior change, seek John's decision.
- [x] #4 On unchanged historical-rule positions, compare fixed-depth observations against MSH-294 before and after the interface work, controlling settings and fresh state; investigate differences. Record a frozen interface-ready, rule-unchanged classic revision separately from later rules changes.
- [x] #5 Test normal and failure paths: search/application, reset, invalid requests, malformed or missing replies, EOF, time limits, process death, watchdog and cleanup, state mismatch and score exclusion. Run applicable process CI and short end-to-end probes on both games where rules agree. Preserve diagnostics for real divergences; never silently replace a move or score a synchronization failure.
- [x] #6 Document opt-in build/run commands, revision provenance and the historical-comparison exception to the no-independent-opponent program in the strength guides on main. Use MSH-294 cross-branch workflow. Do not merge classic code into main.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Classic side (branch claude/msh-295-classic-interface from classic-benchmark, own worktree): add benchmark/interface.cpp, a line-protocol executable linked to the unchanged engine library. It registers IterDeepSearch<ObservedSearch>, where ObservedSearch derives from AlphaBetaMemory only to observe each iteration (move, score, nodes) and to add the deadline/node-cap test at the existing 300-node check point (same abort path as the historical stop flag). No file under src/ changes. Commands: new, play (classic input grammar, applied through Engine::MakeMove), go depth/movetime/nodes, board signature, moves, roundtrip self-test, quit, EOF exit. Linux parent-death kill.
2. Main side: thin Rust adapter bin mshogi-classic in mshogi-runner. It speaks the existing internal-search protocol (incremental sessions reused from mshogi-engine), keeps one classic child per game, sends each new history action once with play and checks the classic board signature (owner+promotion per square) against the current rules; maps the classic best move back to the unique effect-equal current action; never substitutes. Classic telemetry identity accepted by the engine protocol; score clamped to the heuristic range and marked diagnostic.
3. Tests: Rust unit tests for encoding/signatures over legal actions; adapter tests with a scripted fake classic engine for malformed/missing replies, EOF, process death, state mismatch, divergence; runner-level failure handling reused.
4. Cloud Build: build classic interface + Rust bins on Linux; AC4 fixed-depth comparison against MSH-294 observations; C++ round-trip self-test; short end-to-end match probes for Chu and Tenjiku; record divergences for MSH-296/297.
5. Docs on main (classic-benchmark.md, strength-harness.md, roadmap exception), tag classic-benchmark-interface-v1, review, checks, integrate both branches.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Progress (claude, 2026-12-01). Classic branch claude/msh-295-classic-interface (worktree in the session scratch directory): b822414 adds benchmark/interface.cpp (mshogi-classic-engine), check_interface.py, cloudbuild-interface.yaml; no src/ change (console SHA-256 on Linux still ce555be7..., same as MSH-294). Main branch claude/msh-295-harness: ea6db8d adds crates/mshogi-runner/src/classic.rs (adapter bin mshogi-classic), fixture and tests; engine protocol accepts the classic identity for Chu/Tenjiku. Local tests: classic unit 4/4, integration tests/classic.rs 9/9, tools.strength test_strength 17/17. Cloud Build 6ae8248d (classic interface checks) running. Feasibility of the end-to-end probe (one Cloud Build E2_HIGHCPU_8, not Batch): Rust release build about 10 min plus about 25 min of short games (Chu 6 games 10+0.2 at most 80 plies; Tenjiku 4 games per profile 20+0.5 at most 60 plies; Chu fixed depth 2 games; classic self-play 4 games per game/profile 10+0.2 at most 300 plies, each game wall below 120 s at 4 workers); projected cost below US$1.

Linux check build 6ae8248d (classic b822414): fixed-depth console vs interface identical in all 12 MSH-294 sessions and equal to the MSH-294 observations (Chu start d1-d5 36/0, 109/20, 1487/41, 12964/11383, 61282/15009 with Ln7j-7h; Tenjiku d1-d3 74/2405 -5453, 357/12545 +5453, 6326/159461 -5453 with B3n-2o); console SHA-256 ce555be7... unchanged. The round trip failed at a Chu position with a Lion double capture (10f-9e-8d): the engine parser keeps the first victim twice. Review (independent subagent) found the same defect plus: play skipped the classic Lion-capture checks; time spent on restart/replay was not charged; a deadline could stop depth 1 with 300+ root moves; nodes 0 meant no cap; the rules word was not checked; doc gaps. All fixed: classic c222ee1 plays the generated Move whose text matches (Game::MakeMove, as the engine plays its own moves) and tests the deadline only after the first completed iteration; main 1db7184 checks rules historical, sends the remaining budget, answers nodes 0 as incomplete, and corrects the guide. Windows process CI: the hung-child test reports Cleanup instead of Timeout on Windows (inherited pipes); test accepts either (37198e3).

Classic integration: classic-benchmark fast-forwarded 0af6ea5..c1b8511 (b822414 interface, c222ee1 exact-move play and deadline after depth 1, c1b8511 duplicate generated moves); tag classic-benchmark-interface-v1 -> c1b851131dffd2b8d892a900801df783aa6cf383 (interface-ready, rule-unchanged; git diff legacy-cpp..c1b8511 -- src is empty). Final Linux check build 0133e9b1 (E2_HIGHCPU_8, ubuntu 24.04 pinned, g++ 13.3.0): ALL CHECKS PASSED. 14 fixed-depth sessions console = interface (including 120-ply Chu and 80-ply Tenjiku depth-1 games); MSH-294 values reproduced; console SHA-256 ce555be7... unchanged; mshogi-classic-engine 08726c2e...; round trip Chu 5996 moves/121 positions, Tenjiku 6728/81; deadline overrun Chu 1-10 ms, Tenjiku up to 1.7 s at 100 ms budgets (depth 1 1.5-1.9 s). GCS gs://mshogi-experiments-216675633801/runs/msh-295/0133e9b1-a784-4455-bdf4-393e5b6712a8/ (earlier runs 6ae8248d, e8552b35 found the double-capture and duplicate-move issues).
End-to-end probe, Cloud Build a2f78c6a (main 37198e3, Rust 1.99.1 builder image, classic 08726c2e): current mshogi vs mshogi-classic and classic self-play through tools.strength match/selfplay, runner replay passed for every report. Results: Chu clock 10+0.2 x 6 games: 2 reached the 80-ply limit, 4 stopped on divergence; Chu fixed (classic depth 2 vs 50k nodes): 1 at 40-ply limit, 1 divergence; Chu classic self-play 10+0.2: 2 at the 300-ply limit, 2 divergences at plies 254/260; Tenjiku: every game stopped within 23 plies by divergence or the classic clock (classic loses on time at 10+0.2 and 20+0.5). No divergence was scored; every stop is an unscored typed failure with the move text. GCS gs://mshogi-experiments-216675633801/runs/msh-295/e2e-a2f78c6a-fb23-47a6-8b6f-0fb24ca89411/ (summary.txt, reports.tgz).
Rule disagreements seen (input for MSH-296/297; current rules accepted the move unless noted): Chu - classic refuses current moves 7b-5d (twice, Gote, early), 7c-5e, 12g-10i (two-square diagonal/oblique jumps); classic chooses moves with no current equal: 12k-12l+ (promotion on a move the current rules do not allow to promote, or no such move), 7c-6d. Tenjiku Adams - classic chooses long jumps/ranges with no current equal: 10m-10f, 7d-7k, 7m-7e, 7d-7l+; classic refuses current 10n-10n-11m (Lion Hawk-type double move with a capture-free first step at its origin?). Tenjiku Muller - classic refuses the current pass 8m-8m at ply 3 in every game from those openings. The squares are classic notation (file + rank letter, rank a = Gote side). Exact positions are in the reports.
Cost: Cloud Build about 90 E2_HIGHCPU_8 minutes in total, about US$1.5 (MSH-294 builds not included). GitHub process CI (ubuntu, macOS, Windows) passed at 37198e3.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Exposed the historical C++ engine to the existing strength harness. Classic side (classic-benchmark c1b8511, tag classic-benchmark-interface-v1; no src/ change): benchmark/interface.cpp (mshogi-classic-engine) links the unchanged engine library, plays the historical iter-deep search, applies each history move as the exact generated Move, writes moves from the Move object with a board signature, and adds the deadline and node cap only at the existing 300-node check point through the historical abort path (deadline after the first completed iteration). Main side: mshogi-classic (crates/mshogi-runner/src/classic.rs) answers internal-search requests for Chu and Tenjiku, keeps one classic process per game (fresh for fixed work), sends each new action once and checks the classic board after it, maps the classic choice to the current action with the same effect, and returns typed unscored failures for any divergence; the engine protocol accepts the classic identity for Chu and Tenjiku; strength manifests record the classic executable. Why: MSH-296/297 and MSH-298/299 need a reproducible historical opponent under the same clocks, replay and reports. Verification: Linux checks (Cloud Build 0133e9b1) show console and interface identical in 14 fixed-depth sessions, equal to MSH-294; move round trip on 12,724 moves; Rust unit/integration tests; process CI on Linux, macOS and Windows; end-to-end probes (Cloud Build a2f78c6a) played Chu games to 80 and 300 plies with replay; independent review findings fixed (including a Lion double-capture corruption in the engine parser path). Cost about US$1.5. Follow-ups: MSH-296/297 have the observed rule disagreements in the notes (Chu two-square jumps, promotion, Tenjiku long jumps, Muller pass); Tenjiku classic depth 1 takes about 1.7 s on Linux, so MSH-299 needs a slow enough clock.
<!-- SECTION:FINAL_SUMMARY:END -->
