---
id: MSH-299
title: Classic versus Current Tenjiku Shogi Comparison
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-02T14:10:00Z'
labels:
  - tenjiku
  - strength
  - model:large
  - effort:high
dependencies:
  - MSH-297
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 283000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Run a bounded benchmark pilot between rules-harmonized classic Tenjiku and frozen current classical Tenjiku under identical rules and equal thinking time. Assess Adams and Muller separately and establish feasibility of a larger comparison.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Freeze both source revisions, builds and settings and verify MSH-297 conformance evidence for both profiles at the selected revisions. Identify the original tag, interface-ready classic reference and harmonized revision. Prefer the accepted current classical baseline or a clearly identified later classical revision. Keep neural evaluation out of this comparison and results separate by profile.
- [ ] #2 Use the shared strength tool and preselected balanced opening pairs, both colors, actual charged thinking time, clocks, hash settings, hardware, concurrency and limits. Use equal time, not equal nodes or depth. Do not filter openings to accommodate known rule incompatibilities or select games by result.
- [ ] #3 Complete a small bounded pilot for each profile, preferably beginning with the established 60+1.5 control if feasible. Verify replay, completion, timing and cost. Retain all scheduled outcomes and causes. A rules or synchronization mismatch is a defect: stop affected games, keep evidence, fix or create a blocking task and rerun affected comparisons under a fixed method. Never score invalid games or silently replace moves.
- [ ] #4 Report wins/draws/losses, paired scores and uncertainty where estimable, timing, terminal causes and failures separately per profile. No public Elo claim or pooled result across profiles. Explain that this compares rules-harmonized historical implementations at equal time, including implementation speed, not the untouched historical engine or an isolated algorithm ablation.
- [ ] #5 Record commands, revisions, cost and evidence location under existing run-data rules. If a substantial campaign or formal qualification is justified, propose its time control, sample size, feasibility, cost and stopping rule for John's approval and create a follow-up task. Retain verified classic revisions as reusable pinned opponents. The pilot does not reopen the accepted classical baseline or block learned evaluation.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Freeze: classic classic-benchmark-tenjiku-v1 67b35de, mshogi-classic-engine b1ac001d (MSH-297 Cloud Build 864f0c28). Current engine: accepted Tenjiku baseline 747e7db (speaks engine protocol 7; Tenjiku rules, search and evaluation equal main). Runner, helper and mshogi-classic from main 7fba6a0 (crates equal 97f6985, the main revision that 864f0c28 checked). Linux builds with tools.strength.cloud_build; worker image from tools/experiments/Dockerfile pinned by digest.
2. Calibration (fixed before play, not scored): per profile, current vs classic at 60+1.5, 768 plies, catalog openings 97..100 (outside the pilot seeds), both colors, 4 games per c3-standard-4. Accept 60+1.5 only if no game ends on a classic clock loss, the classic lowest clock before a turn stays at least 5 s, and no divergence or harness failure. Else calibrate 180+3 (MSH-297 probe control) the same way.
3. Pilot per profile (fixed before play): tenjiku-PROFILE-openings-v1 seeds 1..16 in catalog order, both colors, the chosen control, --max-steps 768, default watchdog and game wall, 4 bins of 4 pairs per profile, one c3-standard-4 per bin, --min-pairs 30 so no SPRT stop. Keep every outcome and cause.
4. Report per profile: W/D/L, pentanomial, score interval, depth/time per side, stops, failures; replay by the driver. No pooling.
5. Notes, guide update, proposal for a larger campaign only if justified.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Freeze (claude, 2026-12-02). Revisions: original legacy-cpp 941cd4d; interface-ready classic-benchmark-interface-v1 c1b8511; harmonized classic-benchmark-tenjiku-v1 67b35de (Adams mshogi.tenjiku.adams1999-modern.v1, Muller mshogi.tenjiku.muller-completed.v1). Classic executable mshogi-classic-engine SHA-256 b1ac001d318c77a6675bd7816ff443428896296586ef41fe65af749d44179612, the binary of MSH-297 Cloud Build 864f0c28 (ubuntu 24.04 pinned, g++ 13.3.0, -O2 -DNDEBUG). Conformance there, per profile: fixtures 410 assertions 0 failed; depth-2 effect trees (Adams 4,961, Muller 5,546 leaves), 10,000 random diagrams and 12 seeded walks without difference; current-vs-classic probes at 180+3 in both colors without divergence. 864f0c28 checked main 97f6985; crates/, Cargo.toml and Cargo.lock at main 7fba6a0 equal 97f6985, so the runner, helper and mshogi-classic adapter are the checked ones. Current engine: the accepted Tenjiku baseline 747e7db (MSH-53, evaluation 0bbfd9c, no learned evaluation). Unlike the Chu baseline of MSH-298, it speaks engine protocol 7, so it runs under the current harness. Between 747e7db and main no Tenjiku rules, search or evaluation code changed (mshogi-core and mshogi-search diffs are Chess/Shogi/Xiangqi records, history undo and a timing refactor). Builds: mshogi from 747e7db; mshogi-match, strength and mshogi-classic from main 7fba6a0. Hash: current Tenjiku engine table per process, kept for the game; classic 131,072 entries per side, fresh process per game. Both single-threaded. Worker image worker:msh299-7fba6a0 = sha256:b55c4bed5b01fbdf87a5b26b9b4ce354769f410838d5582c2cf6fc05f3924cbe (Cloud Build 6002a929, FROM worker@sha256:37596ae3, tools/experiments and tools/strength of 7fba6a0, the MSH-298 recipe).

Feasibility (before play). Clock policy: the runner gives each turn R/30 + 0.75 x increment (less a 50 ms reserve). At 60+1.5 an engine that spends its budget converges to R = 11.25 s and 1.5 s per turn. Classic Tenjiku depth 1 takes 1.2-1.5 s at the start and up to about 4 s in mid-game on Linux (MSH-297), and the deadline is tested only after depth 1 and every 300 interior nodes (not in quiescence or the root sort). In MSH-297 probes at 180+3 (budgets about 6 s) the classic engine overran its budget by up to 0.73 s per turn. When depth 1 takes D > 1.5 s, a long game drains the classic clock by about D - 1.5 s per turn once R/30 + 1.125 < D; with D = 2.5 s that is about 40 classic turns before a time loss. MSH-297 probe games ended in 44-53 plies (Muller) or reached their 60-ply limit (Adams). So 60+1.5 is uncertain and needs data (coordinator instruction): a calibration before the pilot. Calibration: per profile one c3-standard-4, current vs classic at 60+1.5, --max-steps 768, catalog seeds 97..100 (outside the pilot seeds), both colors, 4 games at a time (the MSH-298 concurrency: one searching engine per vCPU); not scored in the pilot. Accept 60+1.5 only if no calibration game ends on a classic clock loss, the classic lowest clock before a turn is at least 5 s, and there is no divergence or harness failure. Else calibrate 180+3 (the MSH-297 probe control) in the same way. Limits: default game wall at 60+1.5 and 768 plies 1,399.2 s; game slot 1,639 s; 8 games per bin at 4 workers = 2 waves = 3,278 s per command; per VM with provisioning and cleanup about 1.03 h x US$0.201608 = US$0.21 upper bound. Calibration 2 VMs US$0.42; pilot (16 pairs per profile, 4 bins of 4 pairs per profile, 8 VMs) US$1.66; builds about US$0.04, Cloud Build below US$0.02. If 180+3 is needed: game wall 2,930 s, about US$0.38 per VM: calibration US$0.76, pilot US$3.0. Worst projected total below US$6 (cap US$10).

Linux builds (Batch, one c3-standard-4 each, builder worker@sha256:7f0cdcf5, rustc 1.99.1, about 145 s each): 747e7db mshogi 0d5a7baf7df390c245c0578f9a3f883420b06c84e9725c486c582d9b97b7166b; main 7fba6a0 mshogi-match 211d7f0920718f55883a4714614293deed3d5e311e2d0e334c4e7cf281fbad96, strength f0e8c4b14c4f6148fa9755778e512430a09d4039cc5c2bb83551f7d77def29ea, mshogi-classic d473b322e0166aaeb583cb35d7e6604a2e4d5220f8794fc12cc3c9d1aaf7c719. Both jobs succeeded in about 5 min, but the two controllers ran at the same time on the one completion subscription; each acknowledged the other's event, so both waited to the campaign deadline (55 min) and then cleaned up (verified absent). Conservative bound US$0.37 in total; the VMs ran about 5 min each (about US$0.03). Run one controller at a time. Calibration job strength-msh299-calibration submitted (manifest from runs/msh-299/prepare.py, image b55c4bed).

Calibration strength-msh299-calibration (60+1.5, 768 plies, seeds 97..100 per profile, 2 c3-standard-4, 4 games per VM; job 23 min; VM bound US$0.154; cleanup verified absent). Not part of the pilot score. All 16 games concluded; no divergence, runner error, watchdog, wall or clock stop; all replayed. Adams: current 6 wins, 2 losses (one royal capture, one bare-royal loss); plies 28..661 (median 74); game wall max 1,091 s. Muller: current 7 wins, 1 loss; plies 32..116; game wall max 261 s. Classic time use: median 1.59 s (Adams) and 2.36 s (Muller) per turn; charged minus budget p99 0.97 s and 2.59 s, max 3.86 s and 3.97 s (26 and 54 turns more than 0.5 s over); lowest classic clock before a turn 12.4 s (Adams) and 7.4 s (Muller). The current engine never exceeded its budget by more than 18 ms; lowest clock 14.2 s. Median completed depth: current 5 (Adams) and 4 (Muller), classic 3 and 2. Decision: the acceptance rule holds (no clock loss, classic lowest clock 7.4 s >= 5 s, no failure), so the pilot uses 60+1.5. Note: in the reports step.player is the participant index (0 candidate, 1 baseline), not the seat; the MSH-298 analyze.py mapped it as the seat for clock statistics (see the MSH-298 correction below).

Pilot strength-msh299-pilot submitted (fixed before play): per profile match --game tenjiku --profile P --candidate ./mshogi (747e7db) --baseline ./mshogi-classic --runner ./mshogi-match --helper ./strength --openings tenjiku-P-openings-v1.json --base 60 --increment 1.5 --first-seed F --max-pairs 4 --min-pairs 30 --max-steps 768 --out P-F, F = 1, 5, 9, 13 (seeds 1..16, catalog order, both colors, no filter); 8 bins, one c3-standard-4 each, 4 games at a time; default watchdog 60 s and game wall 1,399.2 s; projected runtime 3,370 s per bin, VM bound about US$1.7.
<!-- SECTION:NOTES:END -->
