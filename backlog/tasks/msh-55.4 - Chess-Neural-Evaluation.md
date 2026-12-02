---
id: MSH-55.4
title: Chess Neural Evaluation
status: Ready
assignee: []
created_date: '2026-11-29T14:01:00Z'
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
ordinal: 272000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A learned evaluator helps only if the Chess search can use it at speed in the real engine and product. This task delivers the Chess-specific features, model and native Rust inference selected in MSH-55.1.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The Chess features and model selected in MSH-55.1 have a native Rust inference implementation in stable Rust with no unsafe code.
- [ ] #2 Incremental updates through make and unmake are used where measurements justify them, and tests compare them with full recomputation.
- [ ] #3 Rust inference agrees with the PyTorch reference on a fixed position set, exactly for integer-quantized inference or within a stated tolerance otherwise.
- [ ] #4 The learned evaluator is integrated into the Chess search and the product paths (console and UCI engine, desktop, experiment runner). Model selection and identity appear in configuration and output; the classical evaluator stays selectable.
- [ ] #5 Rules, search, cancellation and record tests pass. Search speed with the learned evaluator is measured against the classical evaluator.
- [ ] #6 The way a model ships with the product (embedded or bundled file) is defined and works without Python.
<!-- AC:END -->
