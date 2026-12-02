---
id: MSH-298
title: Classic versus Current Chu Shogi Comparison
status: Done
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-02T14:10:00Z'
labels:
  - chu
  - strength
  - model:large
  - effort:high
dependencies:
  - MSH-296
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 282000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Run a bounded benchmark pilot between the rules-harmonized classic Chu engine and a frozen current classical Chu engine at equal thinking time. Establish initial evidence of their relative playing strength and feasibility of a larger comparison.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Freeze both source revisions, rules profile, executable builds and settings; verify MSH-296 conformance evidence for the selected revisions. Identify the original tag, interface-ready classic reference and harmonized classic revision. Prefer the accepted current classical baseline or a clearly identified later classical revision; do not mix neural evaluation into this comparison.
- [x] #2 Use the shared strength tool and preselected balanced opening pairs, both colors, actual charged thinking time, clocks, hash settings, hardware, concurrency and limits. Use equal time, not equal nodes or depth. Do not filter openings to accommodate known rule incompatibilities or select games by result.
- [x] #3 Complete a small bounded pilot, preferably using the existing Chu clock calibration. Verify end-to-end replay, completion and cost feasibility; retain all scheduled outcomes and causes. A rules or synchronization mismatch is a defect: stop affected games, keep evidence, fix or create a blocking task and rerun affected comparisons under a fixed method. Do not score invalid games or silently replace moves.
- [x] #4 Report wins/draws/losses, paired scores and uncertainty where estimable, timing, terminal causes and other failures. Do not claim a public Elo rating. Explain that this compares rules-harmonized historical search/evaluation implementations at equal time, including implementation speed, not an exact replay of the untouched historical engine or an isolated algorithm ablation.
- [x] #5 Record commands, revisions, cost and evidence location under existing run-data rules. If a substantial campaign or formal strength qualification is justified, propose the time control, sample size, feasibility, cost and stopping rule for John's approval and create a follow-up task. Retain the verified classic revision as a reusable pinned opponent. The pilot does not reopen the accepted classical baseline or block learned evaluation.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Freeze: classic tag classic-benchmark-chu-v1 (e86df44), mshogi-classic-engine 87a33dcc (Cloud Build fb9e553d, the MSH-296 conformance build). Current side: main 6f135d3 (crates identical to b4d6119, which fb9e553d checked with this classic build). Linux mshogi, mshogi-classic, mshogi-match, strength built by tools.strength.cloud_build.
2. Pilot (fixed before play): match --game chu, candidate current mshogi, baseline mshogi-classic, chu-openings-v1 seeds 1..32 in catalog order (no filter), both colors, 10 s + 0.1 s each (MSH-213 Chu control), --max-steps 1000 (MSH-213/52.x), default watchdog 60 s and game wall, 4 games per c3-standard-4, 8 bins of 4 pairs, one VM per bin. --min-pairs 30 > 4 pairs per bin, so no SPRT stop: every scheduled game is played. Keep every outcome and cause.
3. Report W/D/L, pentanomial, score interval, depth/time/nodes per side, stops and failures; replay verified by the driver.
4. Notes, guide update, proposal for a larger campaign only if justified.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Freeze (claude, 2026-12-02). Revisions: original legacy-cpp 941cd4d; interface-ready classic-benchmark-interface-v1 c1b8511; harmonized classic-benchmark-chu-v1 e86df44 (profile mshogi.chu.jcsa2019.v1). Classic executable: mshogi-classic-engine SHA-256 87a33dccb1753c2d317fc8ce210d61db10af00a3f4c5ce390aa9014ecf2f65a3, the binary of MSH-296 Cloud Build fb9e553d (ubuntu 24.04 pinned, g++ 13.3.0, -O2 -DNDEBUG); conformance there: perft 1-4 equal, 225 fixture roots, 150,855 random positions, 0 failures, current vs classic 10+0.2 without divergence. Current engine: the accepted Chu baseline e2658c7 speaks engine protocol 5; the current runner needs protocol 7, so e2658c7 cannot play under the current harness. Use main 6f135d3 instead (a later classical revision): Chu evaluation weights equal e2658c7 (eval.rs differs only in comments), no neural evaluation; later search changes are the shared root search and repetition scan refactors and MSH-285 (legal move after a first-iteration limit). crates/ at 6f135d3 equal b4d6119, the main revision of fb9e553d. Hash: current Chu 16 MB table per process, kept for the game; classic 131,072 entries per side, fresh process per game. Both single-threaded.
Feasibility (before play). MSH-296 current vs classic at 10+0.2: 7 of 8 games concluded (1 at its 300-step limit), concluded games about 245 plies, game wall about 66 s, classic median 0.25 s/turn at depth 3, current depth 5. MSH-213 equal-clock control at 10+0.1: 24 of 26 games concluded, longest 652 plies, 2 at the 1000-event limit. Classic Chu stop overrun 1-10 ms (MSH-295); depth 1 always completes. At 10+0.1 with 1000 plies the clocks charge at most 120 s per game; default game wall 150 s; slot 390 s; 4 pairs per bin with 4 workers = 2 waves = 781 s per command, Batch task about 871 s. 8 VMs x (871 s + 120 s provisioning + 300 s cleanup) at US$0.201608/h = US$0.58 upper bound, plus build VM about US$0.02 and Cloud Build and storage below US$0.10. Projected total below US$0.70 (workstream so far about US$4; task cap US$10). Worker image worker:msh298-6f135d3 = sha256:7e2de4177fdc788b980f0db63f1fe3f36c1be0c67e8cfbb0777a69348ce003f9 (Cloud Build c0adbaf5, FROM worker@sha256:37596ae3, Debian 13, glibc 2.41, libstdc++ 6.0.33, so the Ubuntu-built classic binary runs).

Linux build (Batch, one c3-standard-4, builder worker@sha256:7f0cdcf5, rustc 1.99.1, 167 s, VM bound US$0.017) of main 6f135d3: mshogi 5b4f3236..., mshogi-classic a6a68d4e..., mshogi-match 8da19453..., strength 342004b1...; classic engine 87a33dcc... from fb9e553d. Openings chu-openings-v1.json SHA-256 a28c6bbd....
Pilot strength-msh298-pilot (8 c3-standard-4 Sapphire Rapids VMs, one bin each, 4 games per VM; job ran 110 s; VM bound US$0.107; cleanup verified absent). Command per bin: python3 -m tools.strength.cli match --game chu --candidate ./mshogi --baseline ./mshogi-classic --runner ./mshogi-match --helper ./strength --openings chu-openings-v1.json --base 10 --increment 0.1 --first-seed F --max-pairs 4 --min-pairs 30 --max-steps 1000 --out chu-F, F = 1, 5, ..., 29 (seeds 1..32, catalog order, both colors). Submit: python3 -m tools.strength.cli cloud-submit --manifest pilot-manifest.json --config pilot-config.json --image worker@sha256:7e2de417... --job strength-msh298-pilot. Settings as recorded by the driver: game wall 150 s, watchdog default (60 s), symmetric safety caps 5,000,000 nodes and depth 64.
Result (current engine's view): 64 games scheduled and played, 63 won by the current engine, 0 draws, 0 losses, 1 unscored. All 63 conclusions are mate (Chu royal capture or mate in the runner's terms) won by the current engine: 31 as sente, 32 as gote. Unscored: seed 14, current as sente, stop clock_limit at ply 143: the classic engine used 404 ms and 568 ms at 54 ms and 47 ms budgets (656 and 673 interior nodes at depth 2: time in quiescence or the root sort, which have no deadline test) and its clock ran out at the next turn (current clock 3.3 s). No classic divergence, no runner error, no watchdog or step-limit stop. Pentanomial [0,0,0,0,31] over 31 complete pairs; mean pair score 1.0, harness 95% interval 0.952..1.0, Elo lower bound +517, upper unbounded (degenerate: no lost or drawn game; exact one-sided 95% lower bound for the pair-win rate 0.05^(1/31) = 0.908). All 64 reports replayed (experiment-replay: 'replayed 1 experiment games' each). Concluded games 97..344 plies (median 189); game wall median 36.6 s, max 53.8 s. Timing: current 6,162 turns, median 0.154 s, total charged 1,058 s, median completed depth 5 (late 5), min 1; classic 6,131 turns, median 0.161 s, total 1,116 s, median depth 2 (late 2), min 1. Node counts are not comparable (classic counts interior nodes only). Lowest clock before a turn: current 542 ms, classic 169 ms. Overrun above the move budget (charged minus time_ms): current p50 5 ms, p99 90 ms, max 513 ms (4 turns > 200 ms); classic p50 -5 ms, p99 114 ms, max 521 ms (14 turns > 200 ms). The current engine's overruns are outside this task (both sides had them at budgets below about 120 ms; the runner charges them equally).
Interpretation: this compares the rules-harmonized historical search and evaluation (classic-benchmark-chu-v1) with the current classical engine at equal charged time on the same hardware, including implementation speed. It is not an exact replay of the untouched historical engine (Chu rules, the side-to-move identity that lets the classic search consider Lion passes, and the interface deadline differ) and not an isolated algorithm ablation. No public Elo claim. The pilot does not reopen the accepted classical baseline (e2658c7) or block learned evaluation.
Larger campaign: not proposed. At equal time the current engine won every scored game; more equal-time games would only narrow an interval that already excludes parity by a wide margin, and the comparison is opt-in and not a gate (roadmap). If John wants the size of the gap, the cheap next measurement would be time odds for the classic engine (for example 2x, 4x and 8x its clock, 16 pairs each, same method, below US$1); no task created without his approval. The pinned opponent for later use is classic-benchmark-chu-v1 + mshogi-classic-engine 87a33dcc (docs/m5/classic-benchmark.md).
Cost: build VM US$0.017, pilot VMs US$0.107 (upper bounds), Cloud Build (base probe 0101bb03, worker image c0adbaf5) and storage below US$0.02; total below US$0.15. Task image and build staging deleted; no Batch jobs, VMs or disks remain. Evidence: gs://mshogi-experiments-216675633801/runs/msh-298/ (pilot/tasks/N/chu-F: game reports, summaries, logs; build/; inputs/; operator/operator-final.tar.gz with manifests, configs, receipts, prepare.py, analyze.py and analysis.txt).

Correction (claude, MSH-299, 2026-12-02): analyze.py mapped step.player as the seat, but it is the participant index (0 candidate, 1 baseline). The per-engine clock statistics above mixed both engines in swapped games. Recomputed from the pilot reports: current lowest clock before a turn 2,487 ms, charged minus budget p50 -11 ms, p99 7 ms, max 49 ms (0 turns > 200 ms); classic lowest clock 169 ms, p50 15 ms, p99 135 ms, max 521 ms (18 turns > 200 ms). The W/D/L, pair scores, terminal causes, depth and turn-time statistics were correct (they use the participant index). The guide is corrected.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Ran a bounded equal-time pilot between the rules-harmonized classic Chu engine (classic-benchmark-chu-v1 e86df44, mshogi-classic-engine 87a33dcc, MSH-296 conformance build fb9e553d) and the current classical Chu engine (main 6f135d3; the accepted e2658c7 speaks an older engine protocol, and 6f135d3 has the same evaluation weights and no learned evaluation).
Method: shared strength tool, chu-openings-v1 seeds 1..32 in catalog order, both colors, 10 s + 0.1 s each (MSH-213 Chu control), 1000-step limit, 4 games per c3-standard-4, 8 VMs, no early stop and no filtering.
Result: current engine 63 wins, 0 draws, 0 losses, 1 unscored (classic clock ran out after two late-game turns that overran small budgets by 0.35 and 0.52 s). 31 complete pairs all 2-0: score 1.0, 95% interval 0.952..1.0, Elo lower bound +517, upper unbounded. All 64 reports replayed; no classic divergence. Median completed depth 5 (current) vs 2 (classic) at similar charged time (1,058 s vs 1,116 s). This compares rules-harmonized historical and current implementations at equal time, including implementation speed; it is not the untouched historical engine, not an algorithm ablation and not a public rating.
Cost below US$0.15; evidence gs://mshogi-experiments-216675633801/runs/msh-298/. Guide docs/m5/classic-benchmark.md gains the pinned-opponent rule, the method and the observed Chu stop latency. No larger campaign proposed (the result already excludes parity by a wide margin); optional classic time-odds measurement noted for John. Accepted baseline unchanged.
<!-- SECTION:FINAL_SUMMARY:END -->
