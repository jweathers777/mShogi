---
id: MSH-305
title: Consolidate learned-evaluation campaign tooling
status: To Do
assignee: []
created_date: '2026-12-09T20:03:00Z'
labels:
  - model:large
  - effort:high
  - learning
dependencies: []
ordinal: 289000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Chess learning campaigns left two parallel pipelines, tools/learning/iteration and tools/learning/leaf. Each has its own worker, launcher, supply, reservation and clock logic, bound to fixed campaign paths and digests. Move the generic parts into shared modules and keep each campaign's constants in one small file, so that a later campaign or another game does not copy a third pipeline.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Shared modules provide job submission with completion events, opening reservation with exposure protection, development and regression clocks, stratified estimators, and the formal plan and finish
- [ ] #2 Each finished campaign keeps only a small constants file and can still replay its stored decisions
- [ ] #3 Learning unit tests pass and no stored evidence or asset record changes
<!-- AC:END -->
