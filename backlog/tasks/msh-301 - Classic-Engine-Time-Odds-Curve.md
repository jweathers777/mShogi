---
id: MSH-301
title: Classic Engine Time-Odds Curve
status: Done
assignee:
  - '@claude'
created_date: '2026-12-02T17:14:00Z'
updated_date: '2026-12-02T20:01:00Z'
labels:
  - strength
  - chu
  - tenjiku
  - model:large
  - effort:high
dependencies:
  - MSH-298
  - MSH-299
documentation:
  - docs/m5/classic-benchmark.md
  - docs/m5/strength-harness.md
priority: low
ordinal: 285000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The equal-time pilots MSH-298 (Chu, current engine 63-0) and MSH-299 (Tenjiku, Adams 28-0-4 and Muller 26-0-4) show that the current engines are much stronger than the rules-harmonized classic engines, but not by how much. John asked for the size of the gap as a thinking-time factor: how much more time the classic engine needs to compete. This is an opt-in historical measurement. It is not a gate and does not reopen the accepted baselines.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Use the frozen pilot opponents and methods of MSH-298 and MSH-299 (classic-benchmark-chu-v1 and classic-benchmark-tenjiku-v1 executables pinned by SHA-256, the same current revisions, openings, controls, machine type and concurrency). Give only the classic engine 2x, 4x and 8x its clock, with 16 opening pairs in both colors per factor, for Chu, Tenjiku Adams and Tenjiku Muller separately
- [x] #2 Write a feasibility check before play: every game fits its clock, ply, game-wall and job limits at 8x, with a projected cost. Stay within US$10, and confirm afterwards that all jobs, VMs and disks are deleted
- [x] #3 Keep every scheduled game and its cause. No opening filtering, no score-based selection and no early stop. A rules or synchronization mismatch is a defect: stop the affected games, keep the evidence and report it
- [x] #4 Report, per game and profile, W/D/L, paired scores with uncertainty, and timing for each factor, with the equal-time pilot as the 1x point. Estimate the factor at which the classic engine would score 50%, or state that it lies beyond 8x. No pooled result and no public Elo claim
- [x] #5 Record commands, revisions, cost and the GCS path in the task. Add the result and method to docs/m5/classic-benchmark.md
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Reuse pinned pilot executables and inputs (GCS URIs and SHA-256 from the MSH-298/MSH-299 manifests). 2. Worker image from the pilot recipe (pilot images were deleted). 3. Swap roles so the harness time factor goes to the classic engine. 4. Feasibility, then jobs tenjiku8 and chu, tenjiku2, then tenjiku4 (one factor per Tenjiku job, so concurrent jobs fit the cap). 5. Analyze per game/profile/factor, estimate the 50% factor, update docs/m5/classic-benchmark.md, clean up.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Method freeze (claude, 2026-12-02). Executables and inputs: the pilot manifests unchanged (same GCS URIs and SHA-256). Chu (MSH-298): mshogi 5b4f3236 (main 6f135d3), mshogi-classic a6a68d4e, mshogi-match 8da19453, strength 342004b1, mshogi-classic-engine 87a33dcc (classic-benchmark-chu-v1), chu-openings-v1 a28c6bbd. Tenjiku (MSH-299): mshogi 0d5a7baf (747e7db), mshogi-classic d473b322, mshogi-match 211d7f09, strength f0e8c4b1 (main 7fba6a0), mshogi-classic-engine b1ac001d (classic-benchmark-tenjiku-v1), adams 8f016d09 and muller b3038522 catalogs. No rebuild of executables. Worker image: the pilot images (msh298-6f135d3, msh299-7fba6a0) were deleted after the pilots, so the same recipe (FROM worker@sha256:37596ae3 + tools/experiments + tools/strength) was built again from 02f22e2: worker:msh301-02f22e2 = sha256:edd85e649f313978a265011d3c20a677effda9b2a2f890771077e73515edac84 (Cloud Build bf6ec401, 35 s). Worker-side tools are equal to both pilot revisions: since 6f135d3 and 7fba6a0 only gcp.py (MSH-300 controller wait) and the removal of a --subscription controller option changed. Odds: --candidate-time-factor multiplies only the candidate's base and increment, and the runner config is otherwise symmetric in clock mode (both players 5,000,000-node and depth-64 safety caps, same executables and catalog). So the classic engine is the candidate and the current engine the baseline (--candidate ./mshogi-classic --baseline ./mshogi --candidate-time-factor F). No code change. Harness rows are then from the classic engine's view. Each pair still plays both colors of seeds 1..16 (catalog order, no filter); only which game of a pair is called first changes.
Feasibility (before play). Limits from the harness configure() at 8x: Chu 10+0.1 gives classic 80+0.8, 1000 plies, default game wall 594 s (covers both clocks through 1000 plies), slot 834 s; Tenjiku 60+1.5 gives classic 480+12, 768 plies, game wall 6,296.4 s, slot 6,536 s. Runner clock limits hold (base x factor <= 3,600 s, increment x factor <= 60 s). Jobs (c3-standard-4, 4 games per VM, bins of 4 pairs = 2 waves): tenjiku8 = 8 bins (2 profiles x seeds 1,5,9,13), projected 13,164 s < Batch max run 21,600 s, deadline 13,584 s, tool reserve US$6.09. chu = 4 bins of 3 commands (2x, 4x, 8x), projected 3,801 s, reserve US$0.95. tenjiku24 = 8 bins of 2 commands (2x, 4x), projected 12,246 s, reserve US$5.68. Expected cost from pilot timing (Tenjiku 1x: about 85 s current + 92 s classic charged per game; classic time scales with F): Tenjiku 8x about 0.8-1.7 ks per game, about 1-1.5 h per VM, US$1.6-2.4; tenjiku24 about US$1.5-2; Chu below US$0.4. Expected total about US$4-5. Hard bound: the controller refuses a job when prior spending + its reserve exceeds US$10; tenjiku8 and chu run together with chu's prior set to tenjiku8's reserve (6.10 + 0.95 < 10); tenjiku24 runs after them with the measured prior (split it into 2x and 4x jobs if prior > US$4.3).

Controller: run with the controller venv (google-cloud-storage, google-cloud-pubsub); the first submission with the system python failed at import before any job or object existed (no cost). Plan change: tenjiku24 split into tenjiku2 and tenjiku4 jobs (same commands, one factor each) so that tenjiku2 can run beside tenjiku8 within the cap (prior 6.33 = tenjiku8 reserve + chu bound + build, + reserve 2.33 < 10); tenjiku4 after tenjiku8.
Run chu: strength-msh301-chu (4 c3-standard-4, bins of 2x, 4x, 8x commands for seeds 1,5,9,13; job 1,064 s; VM bound US$0.230; cleanup verified absent). Command per bin and factor F: match --game chu --candidate ./mshogi-classic --baseline ./mshogi --candidate-time-factor F --runner ./mshogi-match --helper ./strength --openings chu-openings-v1.json --first-seed S --max-pairs 4 --min-pairs 30 --out chu-xF-S --base 10 --increment 0.1 --max-steps 1000. Classic view: 2x 0-0-32 (pentanomial [16,0,0,0,0], pair score 0, 95% 0..0.091); 4x 0-0-32 (same); 8x 0-0-31 + 1 unscored ([15,0,0,0,0] over 15 pairs, 0..0.097). All 95 concluded games are mates by the current engine. Unscored: seed 4 (chu-x8-001 game-0004-first, classic as sente), ply 109, stop 'classic divergence: no current action has the effect of classic move 5k-3i' (the adapter found no current legal action with the classic move's effect). This is a rules or synchronization mismatch: kept as recorded, evidence in gs://.../runs/msh-301/chu/tasks/0/chu-x8-001/; follow-up task to diagnose. Timing (classic / current): 2x median 0.30/0.14 s per turn, median depth 3/5, plies median 220; 4x 0.55/0.14 s, depth 3/4, plies 225; 8x 1.04/0.13 s, depth 3/4, plies 249, game wall max 289 s. Classic lowest clock 2.2/4.1/7.1 s; no clock loss at any factor (classic charged minus budget max 440 ms). Classic total charged time 1,226/2,695/5,731 s vs current 573/627/666 s, so at 8x the classic used 8.6 times the current engine's time.

Run tenjiku2: strength-msh301-tenjiku2 (8 c3-standard-4, one bin of 4 pairs each; job 4,609 s; VM bound US$2.053; cleanup verified absent). Command as chu with --game tenjiku --profile P --openings tenjiku-P-openings-v1.json --base 60 --increment 1.5 --max-steps 768 --candidate-time-factor 2. Classic view: Adams 2-0-30, [14,0,2,0,0], pair score 0.0625 (95% 0..0.175); Muller 6-0-26, [10,0,6,0,0], 0.1875 (0.058..0.317). All 64 games concluded (royal capture; one Muller bare-royal loss by the current engine); no divergence, clock loss or failure. Timing (classic / current): Adams median 4.83/2.33 s per turn, depth 2 (late 3)/4, total 5,519/2,611 s, plies median 64, game wall max 445 s; Muller 4.18/2.05 s, depth 3/4, total 7,185/3,437 s, plies median 70 (max 756), game wall max 1,843 s. Classic charged minus budget max 4.0/6.4 s; lowest classic clock 31.9/20.6 s.

Run tenjiku8: strength-msh301-tenjiku8 (8 c3-standard-4; job 7,293 s; VM bound US$3.254; cleanup verified absent). Classic view: Adams 6-0-25 + 1 unscored (seed 3, classic sente, 768-ply step limit), [10,0,4,0,1] over 15 pairs, pair score 0.200 (95% 0.040..0.360); Muller 9-0-23, [8,0,7,0,1], 0.281 (0.130..0.432). Conclusions all royal capture; no divergence, clock loss or failure. Timing (classic / current): Adams median 15.4/1.90 s per turn, depth 3/4, total 35,798/4,404 s (ratio 8.1), plies median 88 (max 411 concluded), game wall median 929 s, max 5,634 s (the step-limit game; wall limit 6,296 s); Muller 15.5/1.91 s, depth 3/4, total 37,661/4,624 s, plies median 111 (max 604), game wall max 4,499 s. Classic charged minus budget max 4.2/2.5 s; lowest classic clock 90.1/89.1 s. Run tenjiku4 submitted with prior US$5.55 (build 0.01 + chu 0.23 + tenjiku2 2.05 + tenjiku8 3.25) and reserve 3.58: 9.13 < 10.

John raised the cap to US$15 on 2026-12-02 (relayed by the coordinator; the planned runs stay within US$10 by the controller bound).

Run tenjiku4: strength-msh301-tenjiku4 (8 c3-standard-4; job 2,211 s; VM bound US$0.978; cleanup verified absent). Classic view: Adams 7-0-24 + 1 unscored, [8,0,7,0,0] over 15 pairs, pair score 0.233 (95% 0.099..0.368); Muller 9-0-23, [7,0,9,0,0], 0.281 (0.154..0.408). Unscored: Adams seed 5 (adams-x4-005 game-0005-second, classic as gote), ply 22, the classic engine ended with SIGSEGV without a reply to 'go depth 64 nodes 5000000 movetime 10528': an engine defect, kept as recorded, follow-up MSH-303 (Classic Tenjiku Engine Crash in Time-Odds Game). Other games: royal capture (one Adams bare-royal loss by the current engine); no divergence or clock loss. Timing (classic / current): Adams median 8.06/1.99 s per turn, depth 3/4, total 15,835/3,854 s, plies median 102, game wall max 1,532 s; Muller 8.39/2.05 s, depth 3/4, total 15,393/3,743 s, plies median 100, wall max 1,663 s. Classic lowest clock 46.6/44.7 s, charged minus budget max 3.3/5.8 s.
Curve (classic view; 1x = pilots on seeds 1..16; game W-L, no draws; pair score with harness 95% interval):
Chu: 1x 0-31 (pilot seeds 1..16, 1 unscored clock loss), 2x 0-32, 4x 0-32, 8x 0-31 (1 unscored divergence); pair score 0 at every factor (upper 95% 0.09-0.10). No classic win, so the 50% factor lies beyond 8x and the data give no estimate.
Adams: 1x 4-28 (0.125, 0.001..0.249), 2x 2-30 (0.063, 0..0.175), 4x 7-24 (0.233, 0.099..0.368), 8x 6-25 (0.200, 0.040..0.360).
Muller: 1x 4-26 (0.107, 0..0.269), 2x 6-26 (0.188, 0.058..0.317), 4x 9-23 (0.281, 0.154..0.408), 8x 9-23 (0.281, 0.130..0.432).
50% factor: beyond 8x for every game and profile (each 8x interval excludes 0.5). Maximum-likelihood logistic fit of game score on log2(factor) (runs/msh-301/curve.py): Adams about +50 Elo per doubling, 50% near 190x, profile-likelihood 95% lower bound 16x, upper open; Muller about +56 Elo per doubling, 50% near 47x, lower bound 10x, upper open. These are extrapolations far outside the measured range, not measurements. The classic engine's charged time was 8.1-8.6 times the current engine's at 8x.
Cost (VM upper bounds): chu 0.230 + tenjiku2 2.053 + tenjiku8 3.254 + tenjiku4 0.978 = US$6.52, plus Cloud Build 35 s and storage below US$0.02; total below US$6.55. All four jobs verified absent after cleanup.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Measured how much more time the rules-harmonized classic engines need against the current engines: only the classic engine got 2x, 4x and 8x its clock, with the frozen MSH-298/MSH-299 executables, catalogs, controls and c3-standard-4 at four games per VM, seeds 1..16 in both colors per factor. The harness time factor applies to the candidate, so the classic engine was the candidate (no code change).
Results, classic view (W-L; pair score): Chu 0-31/0-32/0-32/0-31 at 1x/2x/4x/8x, score 0 at every factor. Adams 4-28 (0.125), 2-30 (0.063), 7-24 (0.233), 6-25 (0.200). Muller 4-26 (0.107), 6-26 (0.188), 9-23 (0.281), 9-23 (0.281). The 50% factor lies beyond 8x everywhere; Chu gives no estimate; a logistic extrapolation gives about 190x (Adams) and 47x (Muller), lower 95% bounds 16x and 10x, no upper bound. At 8x the classic engine used about 8.5 times the current engine's time but reached median depth 3 against 4. No classic clock loss at any odds.
Three unscored games: a Chu divergence at 8x (follow-up MSH-302), a classic Tenjiku SIGSEGV at 4x (follow-up MSH-303), one Adams game at the 768-ply limit. Cost below US$6.55 (VM bounds); jobs, VMs and disks verified absent; worker image deleted. Evidence gs://mshogi-experiments-216675633801/runs/msh-301/. Guide docs/m5/classic-benchmark.md gains the method and the curve. No public Elo claim; accepted baselines unchanged.
<!-- SECTION:FINAL_SUMMARY:END -->
