---
id: MSH-305
title: Consolidate learned-evaluation campaign tooling
status: In Progress
assignee:
  - '@claude'
created_date: '2026-12-09T20:03:00Z'
updated_date: '2026-12-10T11:17:00Z'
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
- [ ] #4 An adaptive multi-candidate equal-time screen plays several candidates against one opponent on common development families in blocks, drops candidates by the paired rule in doc-2 section 8, and reports per-source scores
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-10 (John): approved doc-2 revision 2 first tranche. The campaign needs this consolidation plus the adaptive screen (doc-2 section 8) before Chess stage 1 screening.

From MSH-306 (Generic Learned-Evaluation Stack): the engine now loads only model format 2. Format-1 exports, including the original F1 file a2124a2b…, no longer load natively; the bundled F1 is its exact format-2 re-encoding b392c294… with identical scores. tools/learning/network.py and trainer.py still write format 1, and iteration/common.py still names a2124a2b. Move these tools onto tools/learning/template.py, shards.py and fit.py (docs/m5/learned-stack.md).
<!-- SECTION:NOTES:END -->
