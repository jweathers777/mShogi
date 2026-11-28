---
id: MSH-283
title: Reconcile Documentation with Current Implementation
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-27T12:34:00Z'
updated_date: '2026-11-28T23:22:00Z'
labels:
  - technical-debt
  - model:medium
  - effort:high
dependencies: []
documentation:
  - README.md
  - docs/design.md
  - docs/development.md
priority: low
ordinal: 250900
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow up MSH-235 by auditing remaining architectural, development, protocol, and application documentation against the completed technical-debt campaign and current code. The planning update corrects the known README search-core sentence; verify it as part of the broader audit.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Verify that the README accurately states that all six games use the shared classical search core.
- [ ] #2 Review current architectural, development, protocol, and application documentation against the implementation. Correct obsolete descriptions, references, terminology, and instructions.
- [ ] #3 Preserve durable rules derivations and design rationale. Keep task reports, historical verification narratives, and generated run data out of durable documentation.
- [ ] #4 Verify applicable documentation links and executable examples.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Compare the README and current architecture, development, protocol and desktop guides with the six-game implementation and the MSH-235 and MSH-277 through MSH-282 handoffs.
2. Correct concrete contract and instruction drift. Preserve selected rules, architectural rationale and documented product limits.
3. Check local links and run the applicable command examples with the unchanged implementation. Run the shared check selector, verify the task and integrate.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Audit the resulting implementation after MSH-277 through MSH-282. Reuse the documentation and checks updated by those tasks, then address the remaining cross-cutting gaps.

Checkpoint on codex/msh-283-docs-reconciliation. Audited current docs against MSH-235 and MSH-277 through MSH-282. Verified the README shared-core statement for all six games. Corrected desktop architecture, CLI and protocol behavior, check instructions and stale task-era prose. The scoped CLI examples, wire freshness, local and cited protocol links and Backlog structure passed. Next: compare the integrated diff, run the change-path gate and fast-forward main.
<!-- SECTION:NOTES:END -->
