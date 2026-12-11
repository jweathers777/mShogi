---
id: MSH-308
title: Learned Evaluation Search Coupling
status: To Do
assignee: []
created_date: '2026-12-11T03:49:00Z'
updated_date: '2026-12-11T05:49:00Z'
labels:
  - model:large
  - effort:high
dependencies: []
references:
  - >-
    gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/sources/self-improvement-556-stages-v1/clocks/scale-85.json
  - >-
    gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/sources/self-improvement-556-stages-v1/clocks/scale-115.json
ordinal: 293000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Measure how the Chess learned evaluator score scale and search margins interact. In MSH-55.6, the 0.85× F1 probe scored −12.7 Elo (95% interval −26.8 to +1.4) and the 1.15× probe scored +4.1 Elo (−9.5 to +17.6). Each played F1 on the same 384 development families. Doc-2 section 5 calls for a separate experiment when the estimated change is about 10 Elo.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Run a small grid or SPSA study of score scale and search margins with a fixed learned evaluator and a documented compute budget.
- [ ] #2 Compare the selected settings with the frozen search at equal time on fresh paired openings and report the strength estimate and uncertainty.
- [ ] #3 Record the search result separately from network generation qualification and retain the evidence, settings and costs.
<!-- AC:END -->
