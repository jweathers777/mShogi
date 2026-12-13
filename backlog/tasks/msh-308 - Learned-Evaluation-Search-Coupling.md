---
id: MSH-308
title: Learned Evaluation Search Coupling
status: To Do
assignee: []
created_date: '2026-12-11T03:49:00Z'
updated_date: '2026-12-13T15:36:00Z'
labels:
  - model:large
  - effort:high
dependencies: []
references:
  - >-
    gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/sources/self-improvement-556-stages-v1/clocks/scale-85-v2.json
  - >-
    gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/sources/self-improvement-556-stages-v1/clocks/scale-115-v2.json
ordinal: 293000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Measure how the Chess learned evaluator score scale and search margins interact. On the corrected MSH-55.6 development bank, 0.85× F1 scored −12.2 Elo (95% interval −26.2 to +1.7) and 1.15× F1 scored +5.9 Elo (−7.4 to +19.2). Each played F1 on the same 384 families. Doc-2 section 5 calls for a separate experiment when the estimated change is about 10 Elo.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Run a small grid or SPSA study of score scale and search margins with a fixed learned evaluator and a documented compute budget.
- [ ] #2 Compare the selected settings with the frozen search at equal time on fresh paired openings and report the strength estimate and uncertainty.
- [ ] #3 Record the search result separately from network generation qualification and retain the evidence, settings and costs.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Deferred with the Chess campaign. Keep as a possible bounded methodology study if Chess offers a clear advantage and John authorizes the work.
<!-- SECTION:NOTES:END -->
