---
id: MSH-291
title: Test a low-cost Adams Tenjiku heavy-piece development term
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-28T23:55:00Z'
updated_date: '2026-11-29T08:30:00Z'
labels:
  - tenjiku
  - strength
  - model:large
  - effort:high
milestone: m-5
dependencies: []
references:
  - gs://mshogi-experiments-216675633801/runs/msh-284/
documentation:
  - docs/m5/strength-roadmap.md
  - docs/m5/strength-harness.md
priority: low
ordinal: 268000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
MSH-284 found four independent early Adams positions at ordinary time where a quiet pawn advance freed heavy pieces and a deeper same-family search confirmed a clear loss after the played move. John can decide whether to release a bounded classical evaluation experiment against accepted engine 747e7db.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Measure whether a general, inexpensive evaluation of heavy-piece development addresses the confirmed positions and separate ordinary-clock openings. Measure its search cost.
- [ ] #2 Run the applicable blunder suite and frozen-predecessor fast SPRT. Keep a strength change only with a winning result. Report measured outcomes and retain the accepted engine if the evidence is insufficient.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
John released this bounded evaluation experiment on 2026-11-29. The existing acceptance criteria and task spending cap apply.
<!-- SECTION:NOTES:END -->
