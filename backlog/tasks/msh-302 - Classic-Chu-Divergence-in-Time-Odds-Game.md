---
id: MSH-302
title: Classic Chu Divergence in Time-Odds Game
status: Done
assignee:
  - '@claude'
created_date: '2026-12-02T19:22:00Z'
updated_date: '2026-12-02T20:52:00Z'
labels:
  - chu
  - rules
  - model:large
  - effort:high
dependencies: []
references:
  - docs/m5/classic-benchmark.md
priority: low
ordinal: 286000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
In MSH-301 (Classic Engine Time-Odds Curve), one Chu game at 8x time odds stopped at ply 109 with 'classic divergence: no current action has the effect of classic move 5k-3i': mshogi-classic found no current legal action with the effect of the move that the pinned classic-benchmark-chu-v1 engine (mshogi-classic-engine 87a33dcc) chose. The MSH-296 conformance checks found no difference, so this position shows a rules or synchronization mismatch that they did not cover. Evidence: gs://mshogi-experiments-216675633801/runs/msh-301/chu/tasks/0/chu-x8-001/game-0004-first.* (report with the full record; seed 4, classic as sente, 2026-12-02; deleted by the bucket lifecycle 60 days later).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Replay the record to ply 109 and identify the classic move, the piece and the rule or state that differs (for example Lion trading, the protection state or a synchronization error in the adapter)
- [x] #2 If the classic engine or the adapter is wrong, correct it on the classic-benchmark branch or main with a regression fixture and rerun the MSH-296 Chu conformance checks; if the current rules are wrong, write the question for John
- [x] #3 Record whether the MSH-298 and MSH-301 Chu results need a correction
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Replay the record into the classic engine locally (macOS build with a private Boost shim) and find the differing state. 2. Fix the classic engine on a classic task branch; add a record replay mode to classic_chu_check with the game as fixture. 3. Linux Cloud Build: reference build, check_interface, perft 4, fixtures, diagrams, games, record (fixed and v1). 4. Review, docs, integrate both branches, tag classic-benchmark-chu-v2.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
John approved this task on 2026-12-02 and asked for it to run in parallel with MSH-301.

Cause (claude, 2026-12-02): reproduced locally by replaying the record into one classic process with the recorded movetimes (deterministic with fixed work too: go depth 64 nodes 50000 or 100000 at the classic turns). At ply 108 (position after 116 events) the classic search returned 5k-3i (Free King, a legal current action with that text) but its reported board after the move had an extra gote Blind Tiger on 8f; the classic state after the search differed in the same way. Instrumentation of ChuShogi::CreateMove: a transposition-table hash move whose recorded mover (one gote Blind Tiger, captured, stale square 8f) was not on its source square, where the other gote Blind Tiger stood. The table names the mover by Piece pointer and the key identifies pieces by side and type only, so CreateMove generated the captured piece's moves from its stale square; make/unmake then left the captured piece in mSquares (ghost). Historical defect (legacy-cpp has the same code). No rule difference and no adapter error: the adapter correctly refused the classic effect. Fix: CreateMove returns no hash move when the recorded piece is captured or not on mSquares[mSource] (classic 3064a8b, README f6d368d on claude/msh-302-classic-chu). Local replay with the fix: 5k-3i with the correct board and state. Regression: classic_chu_check record FILE NODES (one process, search before every action with verify 1); fixture crates/mshogi-runner/tests/fixtures/classic/chu-msh302-record.json; with 50000 nodes the v1 engine fails (local macOS: 5 failures from ply 114, 11 min). Review (fresh subagent): fix correct, sufficient and minimal; null return handled by all callers; no valid hash move refused. Doc findings fixed (undetected swaps in earlier games, wording). Interface-side consistency check (piece lists vs mSquares) not added: record already fails at v1. TenjikuShogi::CreateMove has the same code: note added to MSH-303. Cloud Build 53a84cb2 running.

Linux check, Cloud Build 53a84cb2 (classic f6d368d, main 95865c1 tree; ubuntu 24.04 pinned, g++ 13.3, reference flags; rust builder worker@sha256:7f0cdcf5, rustc 1.99.1; E2_HIGHCPU_8, 36 min, about US$0.60). mshogi-classic-engine SHA-256 4e360c66bb24d41d2729c0ca93acee1de0698ae34c0c4e6fa0e1065c25fdcaa6, mShogiConsole 6400ebca. check_interface ALL CHECKS PASSED. classic_chu_check: perft 1-4 36/1296/48315/1801639, unmake errors 0; fixtures 336 positions 0 failures; diagrams 3x3000x20 (127,745 positions, 5.6 M moves, 5,247 verified searches) 0 failures; games 3x30x500 (23,110 positions, 904 searches) 0 failures, games-31 counts equal to MSH-296 fb9e553d; record fixture 50k nodes: chu-v2 0 failures, chu-v1 (87a33dcc) 5 failures; record 100k nodes chu-v2 0 failures. The build status was FAILURE only because the final summary loop ended with grep -c of zero FAIL lines (exit 1); every check exit is in the log, so the out/ artifacts were not uploaded; the log and the evidence report are in gs://mshogi-experiments-216675633801/runs/msh-302/53a84cb2/. Integration: classic-benchmark fast-forwarded 67b35de..f6d368d (3064a8b fix, f6d368d README); annotated tag classic-benchmark-chu-v2 -> f6d368d. Local tools/checks.py run --base origin/main passed. Results: MSH-298 and MSH-301 Chu results need no correction of scores: every classic move was a current legal action with the same effect and the state matched after every action, so no rules outcome changed; the only directly affected game is the unscored MSH-301 8x seed-4 game (already excluded). An undetected piece swap can have made the classic engine search a wrong board in some other games (state shows only type per square); this can only touch classic play quality, and at 0-31/0-32 for the classic engine it cannot change the conclusions. Optional: rerun the Chu points with chu-v2 if exact classic play matters.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Cause: in the MSH-301 8x Chu game the classic engine (classic-benchmark-chu-v1) chose 5k-3i (Free King, a legal current move) but reported a board with an extra gote Blind Tiger on 8f. Its search had played a transposition-table move of the other, captured gote Blind Tiger: the table names the mover by Piece pointer while the position key identifies pieces by side and type only, and ChuShogi::CreateMove generated the captured piece's moves from its stale square; make/unmake left it on the board as a ghost. Historical defect (legacy-cpp); no rules or adapter error; the adapter refused correctly. Fix: CreateMove gives no hash move when the recorded piece is captured or not on its source square (classic 3064a8b; tag classic-benchmark-chu-v2 = f6d368d; engine SHA-256 4e360c66...). Regression: classic_chu_check record mode (one process, fixed-work search before every action) with the game as fixture; v1 fails, v2 passes. Linux checks of MSH-296 rerun on v2 (Cloud Build 53a84cb2): all pass. Review by a fresh subagent: fix correct and minimal; doc findings applied. Cost about US$0.60. MSH-298/MSH-301 Chu scores need no correction (see notes). Follow-up: TenjikuShogi::CreateMove has the same code, recorded in MSH-303.
<!-- SECTION:FINAL_SUMMARY:END -->
