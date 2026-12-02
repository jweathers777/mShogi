---
id: MSH-298
title: Classic versus Current Chu Shogi Comparison
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-02T08:04:00Z'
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
- [ ] #1 Freeze both source revisions, rules profile, executable builds and settings; verify MSH-296 conformance evidence for the selected revisions. Identify the original tag, interface-ready classic reference and harmonized classic revision. Prefer the accepted current classical baseline or a clearly identified later classical revision; do not mix neural evaluation into this comparison.
- [ ] #2 Use the shared strength tool and preselected balanced opening pairs, both colors, actual charged thinking time, clocks, hash settings, hardware, concurrency and limits. Use equal time, not equal nodes or depth. Do not filter openings to accommodate known rule incompatibilities or select games by result.
- [ ] #3 Complete a small bounded pilot, preferably using the existing Chu clock calibration. Verify end-to-end replay, completion and cost feasibility; retain all scheduled outcomes and causes. A rules or synchronization mismatch is a defect: stop affected games, keep evidence, fix or create a blocking task and rerun affected comparisons under a fixed method. Do not score invalid games or silently replace moves.
- [ ] #4 Report wins/draws/losses, paired scores and uncertainty where estimable, timing, terminal causes and other failures. Do not claim a public Elo rating. Explain that this compares rules-harmonized historical search/evaluation implementations at equal time, including implementation speed, not an exact replay of the untouched historical engine or an isolated algorithm ablation.
- [ ] #5 Record commands, revisions, cost and evidence location under existing run-data rules. If a substantial campaign or formal strength qualification is justified, propose the time control, sample size, feasibility, cost and stopping rule for John's approval and create a follow-up task. Retain the verified classic revision as a reusable pinned opponent. The pilot does not reopen the accepted classical baseline or block learned evaluation.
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
<!-- SECTION:NOTES:END -->
