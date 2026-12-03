---
id: MSH-55.2
title: Training Data Infrastructure
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T09:43:00Z'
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
- [ ] #1 mShogi engines generate training positions through one game-agnostic path, with labels from search evaluations at recorded limits, actual game outcomes, or both. Positions and legality come from the Rust rules implementation.
- [ ] #2 Each dataset records its provenance: engine revision, evaluator or model identity, rules profile, generation settings, seeds, opening source and the parent dataset or model generation, if any.
- [ ] #3 Generation from the same inputs gives the same data, or the known nondeterminism (for example time-limited or multi-thread search) is documented and its effect is bounded.
- [ ] #4 Training, validation and test data are separated (for example by game or opening) with no position leakage, and the openings of the strength-qualification matches are not used for training.
- [ ] #5 Datasets have a versioned format with integrity checks and are kept in durable storage that the runs/ lifecycle does not delete. A later generation or game can reuse an existing dataset without regeneration.
- [ ] #6 Tests with independently expected results cover encoding, labels, provenance and splits. No game other than Chess must change to start using the path.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Use a training-only PyO3 batch adapter for rules-owned Chess replay, fixed-work self-play, deeper labels, and shared sparse features. 2. Package source games and split samples with immutable provenance, qualification and model-input exclusions, verified retrieval, and a reusable reader. 3. Exercise independent expectations, repeat generation, publish and fetch a small fixture, measure its yield and throughput, and run integration and platform checks.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 design handoff. Own the training-only batch Python binding to the Rust rules/search, the single Rust Chess piece-square index function, and deterministic single-trajectory self-play with deeper labels. Store compact source games and split shards under learning/. Keep the existing Texel outcome pipeline available. Test cross-split input and qualification-root exclusion and a dataset round trip. Supply a small fixture dataset for MSH-55.3.

Checkpoint on codex/msh-55.2-training-data: implemented the Rust batch binding and sparse encoder, family and input separation, parent dataset checks, and immutable dataset storage. Next: verify focused tests and fixture generation, publish and fetch the fixture, run platform and integration checks.

The first smoke run exhausted its play budget before depth one at ply 64. Use the existing UCI legal fallback and record each fallback ply. Fresh review added checks for opening identities across generations, foreign root shapes, and independent signed label expectations. PyO3 (MIT/Apache-2.0), pythonize (MIT), and maturin (MIT/Apache-2.0) isolate the Python build and convert typed batches. Next: repeat fixture generation and storage round trip.

Fixture, 09869fa, arm64 Mac, one thread: fixture settings and seed 552; 3/3 conclusions, 282 plies, 73 samples (21/30/22 train/validation/test), 1 fallback, 229–237 positions/s (0.31–0.32 s). Play/teacher visited 181,953/241,346 nodes; teacher completed more depth on all retained rows. Rejected 20 small endings, 17 in check, 29 nonquiet, 2 mates. Same bytes at batch size 1 and 8. Published then fetched and compared all bytes at gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/datasets/9adc091782a4b9310f1d68436eabe17bb95436eb1e05bbe7f9a3a2c6d2c68b43/. GCS estimate below $0.01, no Batch jobs or training. The small synthetic-depth fixture tests the pipeline only. Next: finish CI and integration checks on codex/msh-55.2-training-data.

The real strength openings command produced a canonical two-ply qualification record. Passing its catalog directly to --reserved excluded the root. A child generation reused the downloaded fixture and excluded all 73 parent samples. Review findings on aliases, foreign root shapes and signed labels were fixed and independently rechecked. Next: finish the active local and platform checks.
<!-- SECTION:NOTES:END -->
