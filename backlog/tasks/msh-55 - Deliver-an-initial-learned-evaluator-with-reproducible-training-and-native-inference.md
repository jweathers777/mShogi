---
id: MSH-55
title: Iterative Learned Evaluation
status: Done
assignee: []
created_date: '2026-10-25T15:39:00Z'
updated_date: '2026-12-14T12:49:00Z'
labels:
  - model:large
  - effort:max
milestone: m-5
dependencies:
  - MSH-48
  - MSH-109
  - MSH-49
  - MSH-50
  - MSH-51
  - MSH-52
  - MSH-53
  - MSH-54
  - MSH-55.7
documentation:
  - docs/design.md
  - docs/m5/strength-roadmap.md
  - docs/m5/learned-evaluation.md
priority: high
ordinal: 180000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Close the Chess learned-evaluation campaign after the confirmed 64M evaluator completes regression, formal qualification and promotion. Chess established the reproducible learning lifecycle for later games. Preserve the campaign assets and infrastructure for narrowly scoped methods experiments when Chess offers a clear cost or experimental advantage.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The accepted classical Chess baseline, model lineage, data provenance and owner approvals for substantial runs and qualification are recorded.
- [x] #2 Reproducible generation, validation, training, export and native inference preserve the same rules profile, encoding and model identity, with independently checked parity and model rejection.
- [x] #3 The learned evaluator is integrated into the supported native product paths with correct rules, search, cancellation and records. Classical evaluation remains available.
- [x] #4 The initial learned generation has qualified against the classical baseline at equal time, with its artifacts retrievable.
- [x] #5 The confirmed 64M evaluator passes formal equal-time qualification against F1, completes frozen-classical regression, and is promoted after successful qualification.
- [x] #6 The independent lifecycle review in MSH-55.7 is complete and material findings are resolved or tracked.
- [x] #7 The final Chess handoff preserves research models, datasets, checkpoints, lineage and tooling and records the deferral of further routine Chess generation, training and scaling.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Acceptance criteria have supporting evidence; failed or unavailable checks are not presented as passed.
- [x] #2 Applicable independent review is recorded and material findings are resolved.
- [x] #3 Relevant documentation and follow-up tasks are current.
- [x] #4 The result is integrated into the recorded integration branch with a durable completion or handoff summary.
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Owner refinement2026-11-08: deeper Chess strength analysis returns during learned-evaluation research, after initialconventionaldiagnostic49.2 andconventionaldevelopment acrossgames. Do not repeatedlybenchmark small Chess improvements beforeShogi/Xiangqi. Any later substantial training/strengthstudy stillneeds explicitmaterialresourceapproval; this note authorizes no training, compute or implementation in49.2.

2026-11-29 (John): revised from 'Deliver an initial learned evaluator' into the parent of MSH-55.1 to MSH-55.7. Earlier criteria 1-4 are kept in criteria 1-4; criteria 5-8 add iterative self-improvement, no external teachers, equal-time qualification and independent qualification. Work is done in the subtasks; this task depends on MSH-55.7 so that it cannot be selected before them.

John directed this Chess campaign to conclude after successful formal qualification and promotion of the 64M evaluator. Any later Chess methods experiment needs a specific reason and approval when substantial. Chu and Tenjiku research can proceed independently.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The Chess learning campaign is closed. The confirmed 64M export 0b519af7 passed frozen-classical regression and reached H1 against F1 at 46 ordered pairs. Qualified generation 5dce870f was promoted in b593e1f. F1 and classical remain selectable. MSH-55.7 independently reproduced the data, fit, formal decision and product selection, and verified the review fixes. Research assets, including both 128M exports and their corpus and checkpoints, remain retrievable. Further Chess training, scaling and generational experiments are deferred. The next research target is a separately approved Chu follow-up from the MSH-135.2 pilot evidence, then repeated Chu improvement and Tenjiku.
<!-- SECTION:FINAL_SUMMARY:END -->
