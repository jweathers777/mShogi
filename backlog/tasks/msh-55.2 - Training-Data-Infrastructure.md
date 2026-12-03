---
id: MSH-55.2
title: Training Data Infrastructure
status: Done
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T09:47:00Z'
labels:
  - model:large
  - effort:high
milestone: m-5
dependencies:
  - MSH-55.1
documentation:
  - docs/m5/learned-evaluation.md
  - docs/m5/strength-roadmap.md
parent_task_id: MSH-55
priority: high
ordinal: 270000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Every learned generation and every later game needs positions labeled by mShogi engines. This data is expensive to make, so it must be reproducible, traceable and reusable. The generation path is game-agnostic where the requirement is shared; game-specific position encoders are allowed. Chess is the first consumer.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 mShogi engines generate training positions through one game-agnostic path, with labels from search evaluations at recorded limits, actual game outcomes, or both. Positions and legality come from the Rust rules implementation.
- [x] #2 Each dataset records its provenance: engine revision, evaluator or model identity, rules profile, generation settings, seeds, opening source and the parent dataset or model generation, if any.
- [x] #3 Generation from the same inputs gives the same data, or the known nondeterminism (for example time-limited or multi-thread search) is documented and its effect is bounded.
- [x] #4 Training, validation and test data are separated (for example by game or opening) with no position leakage, and the openings of the strength-qualification matches are not used for training.
- [x] #5 Datasets have a versioned format with integrity checks and are kept in durable storage that the runs/ lifecycle does not delete. A later generation or game can reuse an existing dataset without regeneration.
- [x] #6 Tests with independently expected results cover encoding, labels, provenance and splits. No game other than Chess must change to start using the path.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Use a training-only PyO3 batch adapter for rules-owned Chess replay, fixed-work self-play, deeper labels, and shared sparse features. 2. Package source games and split samples with immutable provenance, qualification and model-input exclusions, verified retrieval, and a reusable reader. 3. Exercise independent expectations, repeat generation, publish and fetch a small fixture, measure its yield and throughput, and run integration and platform checks.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 design handoff. Own the training-only batch Python binding to the Rust rules/search, the single Rust Chess piece-square index function, and deterministic single-trajectory self-play with deeper labels. Store compact source games and split shards under learning/. Keep the existing Texel outcome pipeline available. Test cross-split input and qualification-root exclusion and a dataset round trip. Supply a small fixture dataset for MSH-55.3.

Fixture run on arm64 macOS at 09869fa. Used the settings and seed 552 in docs/m5/training-data.md. All three games ended in White checkmates. The 282 plies produced 73 retained rows (21 train, 30 validation, 22 test), 229–237 positions/s in two single-thread runs of 0.31–0.32 s. The teacher reached a greater depth on all retained rows. Rejected 20 small endings, 17 positions in check, 29 nonquiet moves and 2 mate scores. The first implementation stopped on node exhaustion at ply 64; the final run recorded one UCI fallback move. Different batch sizes gave identical bytes. These measurements cover the fixture only.

Published and verified gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/datasets/9adc091782a4b9310f1d68436eabe17bb95436eb1e05bbe7f9a3a2c6d2c68b43/. The bucket expiration rule applies only to runs/. A child dataset excluded all 73 parent rows. The normal strength opening producer supplied a canonical qualification root that the generator excluded. Estimated GCS cost below $0.01; no Batch VMs. Timing and local check logs: gs://mshogi-experiments-216675633801/runs/MSH-55.2/09869fa/.

Checks: six learning tests on Linux, macOS and Windows (GitHub Actions 47077949437); full integration command against origin/main, including 1,198 Rust tests, deep Chess perft, 578 frontend tests, 115 fixture checks and Python tooling and strength tests. Backlog doctor and documentation links passed. Fresh review verified corrections to opening aliases, foreign root handling and retained labels. PyO3 (MIT/Apache-2.0), pythonize (MIT), and maturin (MIT/Apache-2.0) provide the training-only binding and wheel build.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Delivered reproducible, rules-replayed Chess self-play with deeper labels, a shared sparse Rust encoder and verified, versioned dataset shards. Opening families, reserved roots and model-input identity protect the splits across generations. All required checks passed. MSH-55.3 can fetch the 73-row fixture by its committed ID and train from all three partitions.
<!-- SECTION:FINAL_SUMMARY:END -->
