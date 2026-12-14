---
id: MSH-55.7
title: Learning Infrastructure Qualification
status: Done
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-14T12:48:00Z'
labels:
  - model:large
  - effort:xhigh
milestone: m-5
dependencies:
  - MSH-55.6
documentation:
  - docs/m5/learned-evaluation.md
  - docs/m5/strength-roadmap.md
parent_task_id: MSH-55
priority: high
ordinal: 275000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Independently verify and close out the Chess learning lifecycle for MSH-55 after the confirmed 64M campaign completes. Review findings provide reusable guidance to other games, which proceed on their own prerequisites.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A fresh agent session or subagent that did not write the work reviews the complete lifecycle: data generation, provenance, training, export, inference and product integration.
- [x] #2 Reproducibility is checked: a dataset sample and a training run (or a bounded part of it) are reproduced from the records.
- [x] #3 Native integration correctness is checked: rules, search and cancellation tests, inference agreement and model rejection.
- [x] #4 Strength evidence is checked: SPRT parameters chosen in advance, equal-time conditions, no score-based selection and the generation lineage.
- [x] #5 Computational efficiency is reviewed: cost per generation, reuse of data and checkpoints, inference speed and resource use.
- [x] #6 Suitability for the other games is assessed, with the shared and Chess-specific parts listed as inputs for MSH-135.
- [x] #7 Material findings are fixed or tracked in new tasks, and the verdict is recorded in this task.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Verify the durable Chess dataset and training reproduction, native behavior, first formal boundary and promoted product. Record evidence, resolved findings and the shared and game-specific inputs for MSH-135.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 design handoff. Independently retrieve a published dataset, checkpoint, model and generation record from learning/ without temporary run files. Trace a pre-move label through a Rust replay, exercise export-to-engine parity, and verify qualification, resumption and ancestry. Identify the shared parts and the Chess-specific parts a later game must supply.

Independent review on codex/msh-55.7-independent-review of the product integrated at b593e1f. The reviewer did not implement the Chess campaign. All reviewed learning assets were retrieved from learning/chess/mshogi.chess.match.v1 in the project bucket. No new cloud jobs ran.

Dataset and training reproduction. Rust regenerated the three published bootstrap fixture games and all 73 retained pre-move inputs, search labels and mover-relative outcomes (21 train, 30 validation, 22 test). Re-running the historical one-thread fixture at 60a91d3 with seed 553, pausing at step 2 and resuming through step 24, reproduced the published model 6016e609 at selected step 3. Validation loss was 0.11604059 and test loss was 0.14082747. For the actual 64M dataset 7ac7ae0d, F1 replayed games 0 through 3 from the registered opening catalog at 1,250 nodes and seed 55603. All 209 packed rows matched byte for byte. All 549 ordered shard hashes in the fit record matched the dataset manifest. The selected epoch-31 export is 0b519af7. The retained epoch-32 model and Adam checkpoint at update 1,970,272 re-exported its recorded 800a728e. The 128M initial weights reproduced from the recorded seed. A bounded interrupted fit reproduced the uninterrupted model, Adam tensors and export across a mid-epoch resume.

Qualification. The approved plan SHA starts 07a5882d. The audited bank had 1,500 distinct opening families in its fixed source cycle. The first 46 pairs matched their registered slots. Independent native replay passed all 92 deciding game reports. Both color assignments, model and executable digests, 64 MiB hash and all 12,241 UCI search commands matched the equal 60+0.6 conditions. The score-blind ordered test used H0=0, H1=+10, alpha=beta=0.05, earliest check at 30 pairs. The LLR was 2.906044 at 45 and first crossed 2.944439 at 46 with 3.010813. Counts were [0,2,13,18,13], W/D/L 48/38/6, 72.83%, estimated +171.3 Elo. The 18 remaining pairs stayed outside the decision. Frozen-classical regression scored 76.63% on 384 pairs. The durable formal/result.json digest starts 245451e2. Qualified generation 5dce870f retains candidate 10c5edd0, parent F1 36c869f3, export 5fa125a4, corpus 7ac7ae0d and the frozen classical ancestry 33cf3c46.

Native and product verification. Checked integer/native parity, malformed model rejection, incremental make/unmake, search cancellation, ordinary and deep rules/search perft, fresh shell/UCI selection and desktop document save/reopen. Default 64M and explicit F1 and classical all selected the expected engines. Other game documents kept their existing selection. The macOS package smoke verified both physical file digests and executed the packaged sidecar. Three-platform learning and process CI passed (runs 49284550677 and 49284555494). The integrated product tree matches the reviewed tree.

Efficiency. F1 bootstrap cost about US$29.14. The first two iteration attempts cost about US$7.64 and US$16.20. The scaling campaign preserved the 31.23M and 64M prefixes when expanding the corpus, reused one 128M trajectory for the matched-work and full-work comparisons and kept 64M under the preset selection rule. Stage 3 cost US$6.1094, Stage 4 US$12.4198, fresh confirmation US$4.1366, classical regression US$4.4816 and the final formal test including the bank audit US$0.8236. The 128M fit used 10.40 GiB peak RSS. The 64M export is 98,789 bytes. On this Mac, median one-thread rates over eight roots at 200k nodes and three rotated repeats were 2.36M nodes/s for 64M, 2.31M for F1 and 1.46M for classical.

Inputs for MSH-135. Reuse typed packed shards and nested prefixes, seeded fits, resumable Adam state, format-2 quantization and parity, immutable ancestry, source-balanced opening reservations and ordered paired tests at equal time. Each game supplies a rules profile and history replay, legal board/hand/history features and undo deltas, game-specific score calibration and labels, its own opening-family identities, a native protocol adapter and measured resource limits. Chess-specific inputs include its 768-index board map, five-piece fallback, UCI, draw claims and its human/book/seeded catalogs. Standard Shogi already handles hands and drops, and Chu handles original/promoted identity, Lion protection and two-leg captures on the shared stack.

The review found that promoting the default had changed two classical learning bindings and the standalone classical teacher. f934465 made the selections explicit. The corrected regression at b6b397a passed with a fresh native extension: the classical root produced b1c3 at +52 cp and 64M produced e2e3 at +35 cp. The same build reproduced the 73 published rows. c791c5d and f934465 corrected retrieval instructions for the original format-1 F1 bytes and the packed 64M corpus. All material findings are resolved.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The independently reproduced data, training, formal match and product selection support qualification of Chess generation 5dce870f. The ordered test reached H1 at 46 pairs. The classical teacher and archive retrieval findings were fixed and verified. Shared infrastructure and game-specific requirements are recorded for MSH-135. MSH-55 can close the Chess lifecycle.
<!-- SECTION:FINAL_SUMMARY:END -->
