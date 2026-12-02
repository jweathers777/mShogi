---
id: MSH-303
title: Classic Tenjiku Engine Crash in Time-Odds Game
status: To Do
assignee: []
created_date: '2026-12-02T19:59:00Z'
updated_date: '2026-12-02T20:28:00Z'
labels:
  - tenjiku
  - model:medium
  - effort:high
dependencies: []
references:
  - docs/m5/classic-benchmark.md
priority: low
ordinal: 287000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
In MSH-301 (Classic Engine Time-Odds Curve), the pinned classic Tenjiku engine (classic-benchmark-tenjiku-v1, mshogi-classic-engine b1ac001d) ended with SIGSEGV in one Adams game at 4x time odds: no reply to 'go depth 64 nodes 5000000 movetime 10528' at ply 22 (seed 5, classic as gote). The game is unscored. Evidence: gs://mshogi-experiments-216675633801/runs/msh-301/tenjiku4/tasks/1/adams-x4-005/game-0005-second.* (report with the record to ply 22; deleted by the bucket lifecycle 60 days after 2026-12-02).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Reproduce the crash from the recorded position with the same request on Linux (Cloud Batch or Cloud Build), or record that it does not reproduce and why
- [ ] #2 Find the cause (for example a fixed-size buffer at a larger time budget or a deeper search) and correct it on the classic-benchmark branch with a regression check; a corrected engine is a new opponent and needs the MSH-297 checks before use
- [ ] #3 Record whether the MSH-299 and MSH-301 Tenjiku results need a correction
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
John deferred this task on 2026-12-02. It stays To Do until he approves it.

From MSH-302 (claude, 2026-12-02): TenjikuShogi::CreateMove has the same unvalidated transposition-table mover as the Chu defect fixed in MSH-302 (classic-benchmark-chu-v2): the record names the mover by its Piece pointer, the key identifies pieces only by side and type, so a hash move of a captured or displaced equal piece corrupts mSquares (ghost piece). This is a candidate cause of the SIGSEGV; the Chu fix (refuse the record when the piece is captured or not on mSquares[mSource]) applies unchanged. Check with a one-process replay of the record (classic_chu_check record is the Chu model).
<!-- SECTION:NOTES:END -->
