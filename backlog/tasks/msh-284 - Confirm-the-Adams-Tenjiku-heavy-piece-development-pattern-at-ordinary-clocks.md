---
id: MSH-284
title: Confirm the Adams Tenjiku heavy-piece development pattern at ordinary clocks
status: Done
assignee:
  - '@codex'
created_date: '2026-11-27T22:25:00Z'
updated_date: '2026-11-28T23:56:00Z'
labels:
  - tenjiku
  - strength
  - model:large
  - effort:high
dependencies: []
documentation:
  - docs/m5/strength-roadmap.md
  - docs/m5/strength-harness.md
priority: low
ordinal: 251100
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
MSH-53.3 found 14 of 18 clear errors in the shallow Adams sample where a quiet central pawn advance immediately increased Fire Demon or senior general mobility. Verify whether this pattern persists in independent, representative games at normal playing time before considering a change.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Freeze the accepted revision, an independent opening-group holdout, representative game phases, ordinary playing control, a full-game feasibility gate, material depth gain and bounded resources before measurement.
- [x] #2 Report the frequency and loss of missed heavy-piece development against the full eligible denominator; replay native lines and distinguish the effect from alternate moves, same-family instability and chance.
- [x] #3 Record whether the evidence warrants a separately approved, general, inexpensive change. Keep the evaluation unchanged during confirmation and leave the baseline decision to John.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Use all ten MSH-53.4 Adams opening groups left at catalog indices 18,19,21,22,24,25,27,28,30,31 after excluding both MSH-53.3 screens (1–16 and 17,20,23,26,29,32,35,38). Include both colors, every applied ordinary-side move, and unfinished prefixes. Both engines are accepted 747e7db. Only the 60+1.5 side is eligible against its 120+3 twin. For each game and phase (post-opening plies 0–39, 40–119, 120+), sample up to four distinct eligible moves uniformly without replacement, using Python Random with seed string msh284/<catalog index>/<first or second>/<early or middle or late>. Sort ply before sampling. Record counts, inverse sampling weights, unjudged cases, and phase and opening splits.

Use native validated full histories and a fresh accepted search before and after the actual move (64 plies, 2M nodes, 50 s, native terminal override). Score in mover perspective p=logistic(cp/600), clear if before >=.30 and loss >=.30. Require median paired before-depth gain >=2, >=75% strictly deeper, and median gain >=1 per phase. Distinguish same-action score reversals and other alternatives. For differing quiet, unpromoted pawn advances on the central four files (7–10, 1-based), compare native distinct destinations per mover Fire Demon, Great General and Vice General after each alternative and actual move, retaining cases with positive total gain. Search the alternative child with the same budget and compare both children to detect unstable root scores, for every such pawn candidate. Replay played and alternative lines. Report both all such development disagreements and the subset with clear root and sibling losses and material depth gain, raw and probability-weighted frequency and positive loss per eligible turn. Estimate opening-cluster uncertainty and sampling limits for zero events. Favor a separate inexpensive general change only with corroborated clear differences across independent groups; preserve evidence and leave evaluation and baseline to John.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-53.3 screened 72 accepted Adams moves at 60+1.5 from eight archive openings outside the shallow sample. The one clear ordinary-clock error, on a held-out opening, missed a Vice General multi-landing alternative. No clear ordinary-clock error repeated the central pawn pattern.

John released this confirmation task to Ready on 2026-11-28. Use the accepted baseline revision 747e7db for the confirmation. Any proposed evaluation change requires separate approval.

Full-game feasibility before judging: the exact 747e7db MSH-53.4 run completed 62/64 Adams games and 30/32 pairs, with no depth-zero, watchdog, clock or wall stops. Longest concluded game 785 plies, maximum wall 2466.3 s (<2732.4 s), request 6.10 s (<60 s), 1.41M nodes (<5M), 1024 plies and 11981 s Batch limit. Both ply-censored prefixes remain eligible where selected. Reuse the complete archives without another match. For <=240 sampled turns, 16 concurrent lanes across eight c3-standard-4 VMs allow <=15 turns/lane when balanced. Three 60 s watchdogs/turn plus staging and cleanup fit a 4000 s allocation (<= $1.80 at $0.201608/VM-hour), plus $1 for Cloud Build, storage and transfer, under $10. Prior ordinary screen on this machine reached median +3 depth. Handoff on codex/msh-284-adams-development: measurements next; no change to the engine.

Handoff on codex/msh-284-adams-development: the accepted native reader validated all 207 selected moves and histories from the ten independent groups (19 conclusions and one 1024-ply prefix). Early/middle/late sampled/eligible are 80/399, 75/618, 52/698. The diagnostic recovered all 14 original shallow examples and their exact +7 to +18 destination gains. Shared Batch job strength-msh284-confirm is judging both children where applicable with 747e7db on c3-standard-4; audit, cleanup and integration next. Projected VM bound $1.80; inputs and outputs under gs://mshogi-experiments-216675633801/runs/msh-284/.

Confirmation at 747e7db, 60+1.5 vs its 120+3 twin. All 207/207 preselected moves scored. Median player/judge depth 4/7, paired gain +3 in all three phases, 196/207 deeper. Among 1,715 eligible turns, native replay found 398 with any different quiet central pawn advance that increased heavy-piece destinations. The judge preferred such a move in 10/207 sampled turns, all early, out of 74 sampled opportunities. All ten gained destinations from both the starting and played positions and scored higher when both children were searched. Weighted frequency 2.90 per 100 turns. Mean positive sibling-score difference over all eligible turns .00904 (raw .01500).

Four clear misses in four distinct opening groups and boards, none in the discovery set. Catalog index / source color / zero-based post-opening ply: 19/second/2, 24/first/1, 27/second/0, 28/second/0. The alternative gained respectively 21, 13, 16 and 16 heavy-piece destinations over the actual move. Replayed sibling lines used a Fire Demon or Great General on the next friendly turn. Mover probability losses versus the alternative child were .30015, .69207, .51325 and .44088 (mean .48659). Three remain above .44. Frequencies: raw 4/207 (1.93/100), eligible-weighted 1.17/100 (opening-cluster middle 95% .27–2.80). Mean confirmed loss per eligible turn .00567 (.00117–.01389), raw .00940. Early 4/80 sampled (5.01/100 eligible), middle 0/75, late 0/52. Eight total clear root losses (weighted 2.20/100), including two other early Fire Demon choices, a middle same-choice score reversal, and a late capture alternative. Twenty native games from ten catalog groups against one stronger same-family opponent limit inference. Among 59 sampled early turns with a geometric opportunity, an exploratory within-opening permutation of clear labels gives P=.0071 for at least four overlaps by chance. Root and sibling searches share the evaluator, so causal strength gain requires a predecessor game test.

Cloud run: from the verified operator archive, launch.py ran strength-msh284-confirm through tools.strength.anchor_cloud and tools.experiments.gcp, 8 c3-standard-4 VMs, two lanes each. Full histories, all eight clear positions, principal variations, sibling checks, full opportunity census, audit and reproduction instructions: gs://mshogi-experiments-216675633801/runs/msh-284/operator/operator-final.tar.gz. All workers finished, with verified absence of job, VMs and disks. VM upper bound $0.635; including $1 for Cloud Build, storage and transfer gives less than $1.64. The task image and temporary build upload were removed. The pattern warrants testing a general, inexpensive heavy-piece development term separately. MSH-291 (Test a low-cost Adams Tenjiku heavy-piece development term) is unassigned To Do for John. No change to 747e7db or its evaluation. Handoff on codex/msh-284-adams-development: integrate the confirmation and clean up.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The accepted Adams engine missed a quiet pawn advance that freed heavy pieces in 4 of 207 judged ordinary-clock moves from four distinct openings. The weighted estimate is 1.17 misses per 100 eligible turns (opening-cluster 95% range 0.27–2.80). The deeper engine scored both alternatives and all four native lines replayed. All 1,715 turns were checked for geometric opportunity. Estimated total cost was below $1.64 and cloud cleanup passed. Shared changed-path checks, roadmap links and Backlog doctor passed. The results warrant MSH-291 for John to consider. The accepted evaluation and baseline remain in place.
<!-- SECTION:FINAL_SUMMARY:END -->
