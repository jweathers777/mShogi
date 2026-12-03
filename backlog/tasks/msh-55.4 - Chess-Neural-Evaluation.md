---
id: MSH-55.4
title: Chess Neural Evaluation
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T11:15:00Z'
labels:
  - model:large
  - effort:high
milestone: m-5
dependencies:
  - MSH-55.3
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
- [ ] #7 The Rust loader rejects incorrect model identity, rules profile, dimensions, encoding, scales and malformed payloads with a clear error.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Implement and verify the checked Rust model loader and incremental search evaluation. Integrate model selection and identity in the engine, product and experiment paths. Measure equal-work search cost, review the final diff, run required checks, and integrate.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 design handoff. Use the Rust encoder from MSH-55.2 and the actual test export and integer PyTorch reference from MSH-55.3, which directly blocks native parity. Own the loader, full and incremental evaluation, cache invalidation when selecting a model, and all product paths. Bundle a model as a resource file. Exercise synthetic weights before a qualified model exists.

Handoff on codex/msh-55.4-chess-neural-evaluation. Native loader, incremental search, console/UCI, desktop model settings and resources, and experiment selection implemented. All seven export vectors, special-move and reset regressions, UCI/desktop child tests and frontend checks passed. SHA-256 uses the existing MIT/Apache-2.0 sha2 dependency. Next: fresh review, equal-work measurements, affected-platform CI and full integration checks.
<!-- SECTION:NOTES:END -->
