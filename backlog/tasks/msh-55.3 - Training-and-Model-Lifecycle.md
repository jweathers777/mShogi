---
id: MSH-55.3
title: Training and Model Lifecycle
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T10:15:00Z'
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

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 design handoff. Own the trainer, integer export, reference output, checkpoint and generation records. MSH-55.4 owns native rejection. Demonstrate batched CPU training, restoration and digest-checked retrieval on a small fixture. Keep campaign sizing and qualification in MSH-55.5.

MSH-55.2 fixture: read tools/learning/fixture/dataset-id and follow docs/m5/training-data.md to fetch all three verified splits. The reader needs no native extension. Use side-to-move teacher_cp and result_to_move, mover-first sparse inputs, and dataset ID plus game_id when joining replay sources. The fixture has 21/30/22 train/validation/test rows and is for lifecycle checks.
<!-- SECTION:NOTES:END -->
