---
id: MSH-302
title: Classic Chu Divergence in Time-Odds Game
status: In Progress
assignee:
  - '@claude'
created_date: '2026-12-02T19:22:00Z'
updated_date: '2026-12-02T20:18:00Z'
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
- [ ] #1 Replay the record to ply 109 and identify the classic move, the piece and the rule or state that differs (for example Lion trading, the protection state or a synchronization error in the adapter)
- [ ] #2 If the classic engine or the adapter is wrong, correct it on the classic-benchmark branch or main with a regression fixture and rerun the MSH-296 Chu conformance checks; if the current rules are wrong, write the question for John
- [ ] #3 Record whether the MSH-298 and MSH-301 Chu results need a correction
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Replay the record into the classic engine locally (macOS build with a private Boost shim) and find the differing state. 2. Fix the classic engine on a classic task branch; add a record replay mode to classic_chu_check with the game as fixture. 3. Linux Cloud Build: reference build, check_interface, perft 4, fixtures, diagrams, games, record (fixed and v1). 4. Review, docs, integrate both branches, tag classic-benchmark-chu-v2.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
John approved this task on 2026-12-02 and asked for it to run in parallel with MSH-301.

Cause (claude, 2026-12-02): reproduced locally by replaying the record into one classic process with the recorded movetimes (deterministic with fixed work too: go depth 64 nodes 50000 or 100000 at the classic turns). At ply 108 (position after 116 events) the classic search returned 5k-3i (Free King, a legal current action with that text) but its reported board after the move had an extra gote Blind Tiger on 8f; the classic state after the search differed in the same way. Instrumentation of ChuShogi::CreateMove: a transposition-table hash move whose recorded mover (one gote Blind Tiger, captured, stale square 8f) was not on its source square, where the other gote Blind Tiger stood. The table names the mover by Piece pointer and the key identifies pieces by side and type only, so CreateMove generated the captured piece's moves from its stale square; make/unmake then left the captured piece in mSquares (ghost). Historical defect (legacy-cpp has the same code). No rule difference and no adapter error: the adapter correctly refused the classic effect. Fix: CreateMove returns no hash move when the recorded piece is captured or not on mSquares[mSource] (classic 3064a8b, README f6d368d on claude/msh-302-classic-chu). Local replay with the fix: 5k-3i with the correct board and state. Regression: classic_chu_check record FILE NODES (one process, search before every action with verify 1); fixture crates/mshogi-runner/tests/fixtures/classic/chu-msh302-record.json; with 50000 nodes the v1 engine fails (local macOS: 5 failures from ply 114, 11 min). Review (fresh subagent): fix correct, sufficient and minimal; null return handled by all callers; no valid hash move refused. Doc findings fixed (undetected swaps in earlier games, wording). Interface-side consistency check (piece lists vs mSquares) not added: record already fails at v1. TenjikuShogi::CreateMove has the same code: note added to MSH-303. Cloud Build 53a84cb2 running.
<!-- SECTION:NOTES:END -->
