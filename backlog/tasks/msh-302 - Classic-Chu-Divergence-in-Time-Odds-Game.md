---
id: MSH-302
title: Classic Chu Divergence in Time-Odds Game
status: In Progress
assignee:
  - '@claude'
created_date: '2026-12-02T19:22:00Z'
updated_date: '2026-12-02T19:33:00Z'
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

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
John approved this task on 2026-12-02 and asked for it to run in parallel with MSH-301.
<!-- SECTION:NOTES:END -->
