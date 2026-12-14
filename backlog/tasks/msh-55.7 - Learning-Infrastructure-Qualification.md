---
id: MSH-55.7
title: Learning Infrastructure Qualification
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-29T14:01:00Z'
updated_date: '2026-12-14T12:47:00Z'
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
- [ ] #1 A fresh agent session or subagent that did not write the work reviews the complete lifecycle: data generation, provenance, training, export, inference and product integration.
- [ ] #2 Reproducibility is checked: a dataset sample and a training run (or a bounded part of it) are reproduced from the records.
- [ ] #3 Native integration correctness is checked: rules, search and cancellation tests, inference agreement and model rejection.
- [ ] #4 Strength evidence is checked: SPRT parameters chosen in advance, equal-time conditions, no score-based selection and the generation lineage.
- [ ] #5 Computational efficiency is reviewed: cost per generation, reuse of data and checkpoints, inference speed and resource use.
- [ ] #6 Suitability for the other games is assessed, with the shared and Chess-specific parts listed as inputs for MSH-135.
- [ ] #7 Material findings are fixed or tracked in new tasks, and the verdict is recorded in this task.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Verify the durable Chess dataset and training reproduction, native behavior, first formal boundary and promoted product. Record evidence, resolved findings and the shared and game-specific inputs for MSH-135.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
MSH-55.1 design handoff. Independently retrieve a published dataset, checkpoint, model and generation record from learning/ without temporary run files. Trace a pre-move label through a Rust replay, exercise export-to-engine parity, and verify qualification, resumption and ancestry. Identify the shared parts and the Chess-specific parts a later game must supply.
<!-- SECTION:NOTES:END -->
