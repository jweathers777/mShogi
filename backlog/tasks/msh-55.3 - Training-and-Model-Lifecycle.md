---
id: MSH-55.3
title: Training and Model Lifecycle
status: Done
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T10:41:00Z'
labels:
  - model:medium
  - effort:high
milestone: m-5
dependencies:
  - MSH-55.2
documentation:
  - docs/m5/learned-evaluation.md
  - docs/m5/strength-roadmap.md
  - docs/m5/model-training.md
parent_task_id: MSH-55
priority: high
ordinal: 271000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Successive generations need exact knowledge of the data and parent that produced each model, and long training must survive interruption (for example cloud preemption). Without this, a strength result cannot be reproduced or a regression traced.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Python/PyTorch training is reproducible from recorded configuration, seeds, dataset identities and pinned dependencies.
- [x] #2 The validation set selects the checkpoint, the held-out test set measures it after selection, and resuming a saved checkpoint reproduces the next training step.
- [x] #3 Export writes the model format that the Rust inference reads, with a content-based model identity, feature-encoding version, rules profile and ancestry (datasets, parent model, training configuration).
- [x] #4 The exporter produces a small synthetic model, an integer PyTorch reference and known-answer vectors for the Rust loader and inference checks in MSH-55.4.
- [x] #5 A generation record shows each model's ancestry and whether it is a baseline, a candidate or a qualified generation, and how to retrieve it. Models and checkpoints use the durable storage of MSH-55.2.
- [x] #6 Small training runs work locally for tests; campaigns run on Google Cloud Batch through the existing experiment tooling.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Train a configurable Chess sparse model with verified lineage, isolated split access, deterministic batches and resume. 2. Define the model wire format and integer parity fixture. 3. Add immutable checkpoint, model and generation records and a worker spec using the existing Batch transport. 4. Verify the small CPU fixture locally and in platform CI; record throughput, retrieval and the native handoff.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.4 handoff. The little-endian v1 format and retrieval commands are in docs/m5/model-training.md. The committed synthetic.nnue and synthetic-vectors.json give seven checked FENs, both signed half ties, both output limits, and independent transformer clamp and bias cases. All feature lists agree with the shared Rust encoder. Train and export use the configurable sparse width. MSH-55.5 chooses campaign capacity and compute from evidence.

Local arm64 fixture, CLI fit and resume with tools/learning/fixture/training.json at 60a91d3. Used the published MSH-55.2 dataset (21/30/22 rows), paused at step 2 and selected step 3 of 24. Validation loss 0.11604 and held-out loss 0.14083. The next step's model, optimizer, random state and cursor match the uninterrupted run. Twelve measured in-memory steps at batch 1,024 and one CPU thread gave about 237,000 rows/s at width 64 and 142,000 at width 256. Repeated fixture rows exclude I/O and validation. These are readiness measurements, not campaign or GPU estimates.

Batch feasibility. The fixture takes 168 training observations, 240 validation observations and 22 held-out observations. The initial local resume and export took about one second, and the fixture starts no games or search. One c3-standard-4 worker had 300 s and zero automatic retries. Fifteen minutes with setup would cost about $0.05 at $0.201608/VM-hour, plus image build and storage.

First Batch attempt failed to pull the image on the default subnet before Python started. Batch deleted the VM. The same fixture on the project's Batch subnet and reviewed image succeeded in 6.45 s of fit and publication (17 s job runtime). Retrieved the verified model and selected checkpoint from gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/. CPU, limits, commands and asset IDs are in gs://mshogi-experiments-216675633801/runs/MSH-55.3/verification/. Verified both Batch VMs and instance groups were removed. Conservative cost under $0.50 for both Cloud Builds, both VMs and storage. The exported model SHA-256 matched the local fixture. No strength qualification ran.

Fresh review passed after fixes to parent validation, integer fixture coverage and overlapping checkpoint writes. Learning CI passed on Linux, macOS and Windows (47087153930). The first CI attempt could not locate its virtual environment, which was corrected and rerun. Eleven local learning tests, Backlog doctor, documentation links and full integration checks passed. Integration included 1,198 Rust tests, deep Chess perft, 578 frontend tests, 115 desktop fixtures and the tooling tests. Existing pre-commit hooks were already active; the installer preserved their configured absolute path.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Delivered reproducible CPU training with validation selection, held-out scoring and exact next-step resume. Exported a checked native model format and parity fixture, plus immutable ancestry and retrieval for models, checkpoints and generations. The small local and C3 Batch fits, durable retrieval, fresh review and required checks passed. Next task is MSH-55.4 (Chess Neural Evaluation).
<!-- SECTION:FINAL_SUMMARY:END -->
