---
id: MSH-55.4
title: Chess Neural Evaluation
status: Done
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-03T11:51:00Z'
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
- [x] #1 The Chess features and model selected in MSH-55.1 have a native Rust inference implementation in stable Rust with no unsafe code.
- [x] #2 Incremental updates through make and unmake are used where measurements justify them, and tests compare them with full recomputation.
- [x] #3 Rust inference agrees with the PyTorch reference on a fixed position set, exactly for integer-quantized inference or within a stated tolerance otherwise.
- [x] #4 The learned evaluator is integrated into the Chess search and the product paths (console and UCI engine, desktop, experiment runner). Model selection and identity appear in configuration and output; the classical evaluator stays selectable.
- [x] #5 Rules, search, cancellation and record tests pass. Search speed with the learned evaluator is measured against the classical evaluator.
- [x] #6 The way a model ships with the product (embedded or bundled file) is defined and works without Python.
- [x] #7 The Rust loader rejects incorrect model identity, rules profile, dimensions, encoding, scales and malformed payloads with a clear error.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Implement and verify the checked Rust model loader and incremental search evaluation. Integrate model selection and identity in the engine, product and experiment paths. Measure equal-work search cost, review the final diff, run required checks, and integrate.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 design handoff. Use the Rust encoder from MSH-55.2 and the actual test export and integer PyTorch reference from MSH-55.3, which directly blocks native parity. Own the loader, full and incremental evaluation, cache invalidation when selecting a model, and all product paths. Bundle a model as a resource file. Exercise synthetic weights before a qualified model exists.

Handoff on codex/msh-55.4-chess-neural-evaluation. Native loader, incremental search, console/UCI, desktop model settings and resources, and experiment selection implemented. All seven export vectors, special-move and reset regressions, UCI/desktop child tests and frontend checks passed. SHA-256 uses the existing MIT/Apache-2.0 sha2 dependency. Next: fresh review, equal-work measurements, affected-platform CI and full integration checks.

Equal-work timing at de420f4 on Apple M1 Pro. Three single-thread UCI passes, all 18 bench-chess-v1 roots, cold tables, 50,000 nodes per root (900,000 per pass). Median aggregate time: classical 777 ms, synthetic incremental width 64 473 ms, equivalent width 256 751 ms, and width 64 with freshly rebuilt sums 544 ms. All learned runs agreed on scores and PVs. Incremental width 64 used 13% less time than rebuilding. Model quality and strength were not measured. Run benchmark.py with the supplied full-recompute.patch; both and raw measurements are at gs://mshogi-experiments-216675633801/runs/MSH-55.4/de420f4/. Local compute, no Batch jobs, GCS below $0.01.

Review checkpoint on codex/msh-55.4-chess-neural-evaluation. Fixed transactional desktop model verification and cancellation, failure propagation in UCI and experiment diagnostics, and related product documentation. Focused regressions and workspace Clippy passed. Next: verify review corrections and complete integration and platform checks.

Mixed-profile runner regression: retained the embedded evaluator label for participants with multiple classical game profiles; Chess-only classical participants use the Chess evaluator ID. The seven-profile replay test and synthetic/classical two-ply replay passed. Next on codex/msh-55.4-chess-neural-evaluation: finish integration and platform checks.

Final verification handoff on codex/msh-55.4-chess-neural-evaluation. Fresh review through 0865201 confirmed the fixes, including two-profile replay and rejection of a changed digest. Local checks passed: 1,206 workspace/deep-perft tests, 578 frontend tests, 115 wire fixtures, 8 normal and 16 verification host tests, and 59 strength tests. The desktop staged the synthetic resource and its sidecar searched it without an environment override. Vitest initially could not load its native binding in the signed app Node; the remaining suites passed with the bundled development Node 24 runtime. All 47 local documentation links/anchors and Backlog doctor passed. Linux and Windows process/host CI passed. Next: verify the two remaining macOS CI jobs, then integrate and clean up.

Platform checks passed. Process CI 47095924349 and Tauri host CI 47095570242 passed on Linux, macOS and Windows. GitHub initially could not allocate the macOS host runner; its retry passed in nine minutes. Routine CI 47095926174 and learning CI 47094294940 passed. Synthetic weights served only as inference fixtures. No training or strength qualification ran.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Delivered verified native integer Chess inference, incremental updates, and content-identified evaluator selection across the console, UCI, desktop and experiments. Classical remains the default and handles small endings. All seven parity vectors, transition checks, product checks and fresh review passed. On the fixed equal-node benchmark the 64-lane synthetic model took 473 ms versus 544 ms rebuilding each evaluation and 777 ms for classical. MSH-55.5 (Classical Bootstrapping) chooses campaign scale and requires John’s approval before launch.
<!-- SECTION:FINAL_SUMMARY:END -->
