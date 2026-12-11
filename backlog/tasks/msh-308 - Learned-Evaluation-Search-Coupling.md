---
id: MSH-308
title: Learned Evaluation Search Coupling
status: To Do
assignee: []
created_date: '2026-12-11T03:49:00Z'
labels:
  - model:large
  - effort:high
dependencies: []
ordinal: 293000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Measure how the Chess learned evaluator score scale and search margins interact. The MSH-55.6 development probe at 0.85 times F1 scored −12.7 Elo against F1 over 384 pairs, with a 95% interval from −26.8 to +1.4 Elo. This meets the doc-2 section 5 trigger for a separate experiment.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Run a small grid or SPSA study of score scale and search margins with a fixed learned evaluator and a documented compute budget.
- [ ] #2 Compare the selected settings with the frozen search at equal time on fresh paired openings and report the strength estimate and uncertainty.
- [ ] #3 Record the search result separately from network generation qualification and retain the evidence, settings and costs.
<!-- AC:END -->
