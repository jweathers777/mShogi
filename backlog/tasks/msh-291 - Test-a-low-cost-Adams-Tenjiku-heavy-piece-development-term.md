---
id: MSH-291
title: Test a low-cost Adams Tenjiku heavy-piece development term
status: Done
assignee:
  - '@codex'
created_date: '2026-11-28T23:55:00Z'
updated_date: '2026-12-02T21:33:00Z'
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
- [x] #1 Measure whether a general, inexpensive evaluation of heavy-piece development addresses the confirmed positions and separate ordinary-clock openings. Measure its search cost.
- [x] #2 Run the applicable blunder suite and frozen-predecessor fast SPRT. Keep a strength change only with a winning result. Report measured outcomes and retain the accepted engine if the evidence is insufficient.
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

Diagnostic job, 8f1574b vs 747e7db, c3-standard-4, tools.strength.cli match --calibrate at 60+1.5. In the four confirmed positions trial/predecessor matched 3/0 references and avoided 3/1 historical moves. In eight separate openings (41–48) trial/predecessor added 14.0/2.125 heavy destinations on average, with positive gains in 7/2. A depth-6, 500k-node accepted sibling judge favored the trial choices by mean mover probability .184 in the four known positions and .214 in the eight new ones; median player depth was 4.5 and 5 respectively. This is a same-family estimate. At 2.5 s the trial/predecessor avoided 4/2 of eight MSH-284 played moves and 18/9 of 18 MSH-53.3 shallow errors. Both repeated the separate MSH-53.3 ordinary error. Trial passed all 216 one-ply cases per profile. At depth 3 over the eight separate openings, three repeats each, trial/predecessor used 195972/136422 nodes and 11.59/7.49 s including transport (16903/18222 nodes/s). All diagnostic workers and resources removed, VM bound $0.130, GCS runs/msh-291/diagnostic/. Handoff on codex/msh-291-development: the 0/10 Adams SPRT is running from seed 41.

Candidate check on codex/msh-291-development: formatting and Clippy passed. The deterministic depth-2 fixture matched the action and score on all seven profiles; only the Adams node count changed (389 vs 381). Automatic approval review declined the one-entry fixture update pending explicit scope because a changed expected count can hide a regression. The fixture remains intact. Next: complete the unaffected tests and SPRT, then verify the accepted fingerprint on reversion, or request the fixture approval if the trial wins.

Adams 8f1574b vs 747e7db, strength match 60+1.5, c3-standard-4, seeds 41–104. Cumulative 68W/0D/56L, 4 unscored, 60 complete pairs, LLR 0.198, estimate +23.2 Elo. Native scores, hashes, replay and cloud cleanup verified. Batch VM bound $1.324, cumulative estimate including $1 allowance $2.47. gs://mshogi-experiments-216675633801/runs/msh-291/match-041/. Handoff on codex/msh-291-development: continue to the test or spending limit, then integrate the result.

Adams 8f1574b vs 747e7db, strength match 60+1.5, c3-standard-4, seeds 105–168. Cumulative 145W/0D/106L, 5 unscored, 123 complete pairs, LLR 0.913, estimate +51.2 Elo. Native scores, hashes, replay and cloud cleanup verified. Batch VM bound $1.252, cumulative estimate including $1 allowance $3.72. gs://mshogi-experiments-216675633801/runs/msh-291/match-105/. Handoff on codex/msh-291-development: continue to the test or spending limit, then integrate the result.

Adams 8f1574b vs 747e7db, strength match 60+1.5, c3-standard-4, seeds 169–232. Cumulative 229W/0D/147L, 8 unscored, 184 complete pairs, LLR 2.085, estimate +72.8 Elo. Native scores, hashes, replay and cloud cleanup verified. Batch VM bound $1.342, cumulative estimate including $1 allowance $5.06. gs://mshogi-experiments-216675633801/runs/msh-291/match-169/. Handoff on codex/msh-291-development: continue to the test or spending limit, then integrate the result.

Adams 8f1574b vs 747e7db, strength match 60+1.5, c3-standard-4, seeds 233–296. Cumulative 298W/0D/201L, 13 ply limits, 243 complete pairs, LLR 2.368, +63.6 Elo (95% interval +32.4 to +95.9). Checked all 512 reports against native scores, frozen binaries, openings, colors and replay results. All eight fourth-block VMs had completed delete events, and the Batch job, VMs and disks are absent. VM cost upper bound $1.173, total estimate $6.235 including $1 for other costs. gs://mshogi-experiments-216675633801/runs/msh-291/match-233/. Handoff on codex/msh-291-development: John authorized continuation within the $10 cap. Seven c3-standard-4 workers with eight pairs each use the same validated game and job limits for seeds 297–352. The maximum new VM allocation is $3.434, within the $3.765 remaining. Use the current private completion subscription and the frozen worker image.

Handoff on codex/msh-291-development: after reserving capacity for MSH-301, two c3-standard-4 workers became available. Submitted MSH-291 seeds 297–312 with eight pairs per worker and the same limits, maximum new compute $0.981. All VM insert/delete records through seed 296 give $4.426 total compute, $5.426 with the existing $1 allowance. See operator/through-296-vm-lifetimes.json under the task GCS prefix. Next: audit match-297, verify cleanup and continue in order if the SPRT and budget permit.

Adams 8f1574b vs 747e7db, strength match 60+1.5, c3-standard-4, seeds 297–312. Cumulative 318W/0D/212L, 14 ply limits, 258 complete pairs, LLR 2.683 against 2.944, +66.8 Elo (95% interval +36.6 to +98.1). All 544 native reports, replay markers, openings, colors and binaries verified. Both VMs and disks and the Batch job are gone. Upper bound from individual VM lifetimes $0.272, cumulative estimate $5.698 including the $1 allowance. gs://mshogi-experiments-216675633801/runs/msh-291/match-297/. Handoff on codex/msh-291-development: resume at seed 313 under the remaining budget.

Handoff on codex/msh-291-development: continue from seed 313 through 320. Available quota and the remaining task budget allow 1 c3-standard-4 workers, 8 pairs each, with the same 60+1.5 clock, 1024-ply and 5M-node limits. Prior estimate including the $1 allowance is $5.697. Maximum new compute is $0.490. Audit this block before continuing.

Adams 8f1574b vs 747e7db, strength match 60+1.5, c3-standard-4, seeds 313–320. All 16 games concluded. Cumulative 331W/0D/215L, 14 ply limits, 266 complete pairs, LLR 2.939604 below 2.944439, +71.5 Elo (95% interval +41.5 to +102.7). All 560 native reports, replay markers, openings, colors and binaries verified. Job, VM and disk are absent. VM cost $0.082 upper bound, cumulative estimate $5.779 with the $1 allowance. gs://mshogi-experiments-216675633801/runs/msh-291/match-313/. Handoff on codex/msh-291-development: no decision. Continue at seed 321 using available quota and budget.

Handoff on codex/msh-291-development: continue from seed 321 through 384. Available quota and the remaining task budget allow 8 c3-standard-4 workers, 8 pairs each, with the same 60+1.5 clock, 1024-ply and 5M-node limits. Prior estimate including the $1 allowance is $5.778. Maximum new compute is $3.924. Audit this block before continuing.

Adams 8f1574b vs 747e7db, strength match 60+1.5, c3-standard-4, seeds 321–384. Cumulative 397W/0D/275L and 16 ply limits. The 328 complete pairs reached H1 at LLR 2.98742 (boundary 2.94444), +59.9 Elo (95% interval +33.0 to +87.6). Verified all 688 native reports and replay results. All final workers, disks and the Batch job are gone. Block VM cost $1.089 upper bound, cumulative compute $5.868, or $6.868 with the $1 allowance. gs://mshogi-experiments-216675633801/runs/msh-291/match-321/. No further play needed. Handoff on codex/msh-291-development: after merging current main, the game-specific evaluator and search source match the frozen candidate and the deterministic fixture differs only in the Adams node count, 381 to 389. John was asked to authorize that single reference update. Finish documentation, verification and integration.

Integration handoff on codex/msh-291-development, docs checkpoint 86ea954. Current main 1dbe49a is merged. Both-profile release perft/differential/search tests passed (22, two manual benchmarks ignored). Shared checks passed formatting and Clippy; 794 workspace tests passed before fixed_search_matches_recorded_baseline stopped the suite. All seven moves and scores match; only Adams nodes changed from 381 to 389. The fixture at crates/mshogi-engine/tests/data/fixed-baseline.json remains intact pending John’s explicit permission after automatic approval review rejected the earlier edit. Once authorized, change that one number, rerun cargo test --locked -p mshogi-engine --test all_games_timing fixed_search_matches_recorded_baseline -- --exact and python3 tools/checks.py run --base origin/main. Finish integration and cleanup after checks pass. No more cloud games are required. The run archive, final score and VM costs are under gs://mshogi-experiments-216675633801/runs/msh-291/operator/final/.

Recommendation to John: authorize the single Adams expected node count update because the winning evaluator changes static values in the search tree. The merged candidate preserved the recorded choice, score and other profiles. Before final integration, fetch and merge main again. Commit a81a4f0 adds the MSH-302 classic Chu check and fixture, benchmark documentation and task updates. The Tenjiku engine is unchanged there.

John authorized changing only the expected Adams depth-two node count from 381 to 389, then rerunning the integration checks and merging and closing MSH-291 if they pass. Current main a81a4f0 is merged on codex/msh-291-development.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Retained the Adams-only heavy-piece development term. It found the reference pawn advance in three of four confirmed positions and increased heavy-piece mobility on seven of eight separate openings. At depth three it used 196k versus 136k nodes across the benchmark. The frozen 60+1.5 match finished at H1 with 397 wins, 275 losses and 16 ply limits, 328 complete pairs, +59.9 Elo (95% interval +33.0 to +87.6). All cloud workers and disks were removed. The compute bound was $5.868, or $6.868 with the ancillary allowance. John approved the one-value Adams node reference update. Both-profile search, perft and differential checks and the complete integration command passed, including 1,195 Rust and 578 frontend tests. The search and strength guides describe the term. No follow-up is required for this experiment.
<!-- SECTION:FINAL_SUMMARY:END -->
