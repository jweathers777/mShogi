---
id: MSH-55.3
title: Training and Model Lifecycle
status: Ready
assignee: []
created_date: '2026-11-29T14:01:00Z'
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
- [ ] #2 Validation on held-out data, checkpoints and resumption after interruption work and have tests.
- [ ] #3 Export writes the model format that the Rust inference reads, with a content-based model identity, feature-encoding version, rules profile and ancestry (datasets, parent model, training configuration).
- [ ] #4 The Rust side rejects a model with a wrong identity, format or feature encoding with a clear error.
- [ ] #5 A generation record shows each model's ancestry and whether it is a baseline, a candidate or a qualified generation, and how to retrieve it. Models and checkpoints use the durable storage of MSH-55.2.
- [ ] #6 Small training runs work locally for tests; campaigns run on Google Cloud Batch through the existing experiment tooling.
<!-- AC:END -->
