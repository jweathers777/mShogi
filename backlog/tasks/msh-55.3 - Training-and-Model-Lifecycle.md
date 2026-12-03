---
id: MSH-55.3
title: Training and Model Lifecycle
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T10:37:00Z'
labels:
  - model:medium
  - effort:high
milestone: m-5
dependencies:
  - MSH-55.2
documentation:
  - docs/m5/learned-evaluation.md
  - docs/m5/strength-roadmap.md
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
- [ ] #1 Python/PyTorch training is reproducible from recorded configuration, seeds, dataset identities and pinned dependencies.
- [ ] #2 The validation set selects the checkpoint, the held-out test set measures it after selection, and resuming a saved checkpoint reproduces the next training step.
- [ ] #3 Export writes the model format that the Rust inference reads, with a content-based model identity, feature-encoding version, rules profile and ancestry (datasets, parent model, training configuration).
- [ ] #4 The exporter produces a small synthetic model, an integer PyTorch reference and known-answer vectors for the Rust loader and inference checks in MSH-55.4.
- [ ] #5 A generation record shows each model's ancestry and whether it is a baseline, a candidate or a qualified generation, and how to retrieve it. Models and checkpoints use the durable storage of MSH-55.2.
- [ ] #6 Small training runs work locally for tests; campaigns run on Google Cloud Batch through the existing experiment tooling.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Train a configurable Chess sparse model with verified lineage, isolated split access, deterministic batches and resume. 2. Define the model wire format and integer parity fixture. 3. Add immutable checkpoint, model and generation records and a worker spec using the existing Batch transport. 4. Verify the small CPU fixture locally and in platform CI; record throughput, retrieval and the native handoff.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 design handoff. Own the trainer, integer export, reference output, checkpoint and generation records. MSH-55.4 owns native rejection. Demonstrate batched CPU training, restoration and digest-checked retrieval on a small fixture. Keep campaign sizing and qualification in MSH-55.5.

MSH-55.2 fixture: read tools/learning/fixture/dataset-id and follow docs/m5/training-data.md to fetch all three verified splits. The reader needs no native extension. Use side-to-move teacher_cp and result_to_move, mover-first sparse inputs, and dataset ID plus game_id when joining replay sources. The fixture has 21/30/22 train/validation/test rows and is for lifecycle checks.

Checkpoint on codex/msh-55.3-training-lifecycle. Implemented the CPU trainer, wire format, synthetic fixture, asset lifecycle and Batch worker. Next: verify the published fixture locally and in one C3 Batch task, then review and integrate.

Batch fixture feasibility: 21 rows × 8 epochs, 30 validation rows × 8, 22 held-out rows. Local resume and export took under 1 s. The task performs no games or search, so game nodes, clocks, ply and wall limits do not apply. Allow 300 s for one c3-standard-4 worker and zero retries in this smoke check. At $0.201608/VM-hour, 15 minutes including setup is about $0.05. Allow $0.45 for image build and storage, under $0.50 total.

Fresh review: enforce a recorded parent for learned generations, check the producing classical revision, detect activation/bias omissions in the native parity fixture, and reuse logically equal checkpoints when concurrent writers serialize them differently. Fixed the first CI run’s environment discovery by installing the existing native module from the trainer directory. Next: verify rerun, completed Batch assets and integration on codex/msh-55.3-training-lifecycle.

Local arm64 fixture, CLI fit and resume with tools/learning/fixture/training.json: pause after step 2, select step 3 of 24, validation loss 0.11604 and held-out loss 0.14083. Resume matched the uninterrupted optimizer, model, RNG and cursor at the next step. A separate 12-step benchmark reused the fixture in memory at batch 1,024 and one CPU thread: about 237,000 rows/s at width 64 and 142,000 at width 256. This excludes I/O and validation and does not forecast a campaign or compare GPU cost.

First Batch fixture attempt stopped at registry access on the default subnet before Python ran. The VM was deleted. Retried the same settings on mshogi-batch-us-central1 using the reviewed image, with combined build and VM spend still estimated below $0.50. Next: verify artifact retrieval and cleanup, then integrate codex/msh-55.3-training-lifecycle.
<!-- SECTION:NOTES:END -->
