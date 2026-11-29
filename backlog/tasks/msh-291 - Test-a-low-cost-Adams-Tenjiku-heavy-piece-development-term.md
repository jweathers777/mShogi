---
id: MSH-291
title: Test a low-cost Adams Tenjiku heavy-piece development term
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-28T23:55:00Z'
updated_date: '2026-11-29T08:41:00Z'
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

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Compare one Adams-only feature that rewards short open forward lanes from a Fire Demon, Great General or Vice General. Use the accepted 747e7db Linux engine and build a candidate from the same source with only the evaluation patch. Check the four MSH-284 positions, the wider native blunder and one-ply suites, fixed-depth search cost, and first-turn choices on separate ordinary-clock catalog openings 41–48. Use the standard equal-clock paired Adams SPRT, 0/10 Elo, alpha=beta=.05 and minimum 30 complete pairs. Retain only on H1 and corroborating measurements. Otherwise retain 747e7db.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
John released this bounded evaluation experiment on 2026-11-29. The existing acceptance criteria and task spending cap apply.

Feasibility before cloud play. MSH-53.2 concluded 77/80 equal-clock Adams games, longest concluded 535 plies. MSH-53.4 concluded 62/64 at time odds, up to 785 plies, 1.41M nodes and 6.10 s per request. Use 60+1.5 on both sides, 5M nodes per move, 60 s watchdog and 1024 plies: 1656 s combined clock fits the 1821.6 s default game wall. Four games per c3-standard-4, eight pairs/bin fit the 8338 s default task limit. Eight bins have a default deadline 8758 s and a conservative $3.93 VM bound per block at $0.201608/VM-hour. Build and diagnostics project below $1.50, plus $1 for storage and Cloud Build. Follow successive catalog seeds from 41; use actual prior spend for later blocks and stop at the $10 task cap, an SPRT boundary or the 600-pair maximum. Branch codex/msh-291-development.

Candidate checkpoint on codex/msh-291-development. The feature counts up to three empty squares along each of three forward lanes of every current heavy piece on Adams, worth 32 pawn hundredths per square. The wider blunder screen and cloud measurements are next.

Built 8f1574b (747e7db plus the trial evaluator only) using tools.strength.cloud_build pack/submit on one c3-standard-4. VM upper bound $0.016, cleanup verified. Build and binaries: gs://mshogi-experiments-216675633801/runs/msh-291/build/. Both profiles passed 22 focused perft, differential and search tests; two manual representation benchmarks are excluded. Handoff on codex/msh-291-development: ordinary-clock and tactical diagnostics are running; follow with the frozen Adams match.
<!-- SECTION:NOTES:END -->
