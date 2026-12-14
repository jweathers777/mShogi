---
id: MSH-309
title: Run approved cloud experiment stages without a live coordinator
status: Done
assignee:
  - '@codex'
created_date: '2026-12-14T12:08:00Z'
updated_date: '2026-12-14T13:58:00Z'
labels:
  - experiments
  - tooling
  - model:large
  - effort:high
dependencies: []
references:
  - tools/experiments/gcp.py
  - tools/learning/campaign/jobs.py
  - tools/strength/anchor_cloud.py
  - tools/learning/campaign/operations.py
documentation:
  - >-
    backlog/docs/experiments/doc-5 -
    Cloud-experiment-monitoring-and-Codex-continuation.md
priority: high
ordinal: 297000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Reuse the shared Batch subscriber, campaign job records and validators to run an approved sequence while the coordinator and worker are idle. MSH-161 already demonstrated event-driven wait, retrieval and validation. The remaining mShogi work is to connect current learning stages to durable restart, authorization, budget and cleanup decisions. The cross-project exit-to-chat helper belongs to MSH-310.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Normal campaign submit, wait and fixed-sequence commands automatically arm the shared callback for the originating chat; one owner receives the decision after zero model requests during unattended work and routine transitions.
- [x] #2 An approved immutable sequence reuses existing Pub/Sub monitoring, result retrieval and scientific validators, and stops at review, unexpected failure, budget boundary or final analysis. Failure is a nonzero process outcome.
- [x] #3 Durable records identify approval, task, branch, exact settings and jobs, evidence, costs and next action. Submission intent, controller claims and explicit reconciliation prevent duplicate paid dispatch after restart or uncertain submission.
- [x] #4 Dispatch includes spent funds, other active commitments and the next conservative reservation. Cloud task and retry limits remain enforced without the Mac. Failed validation or cleanup preserves evidence and outstanding commitments; the guide states the limits of estimated cloud costs.
- [x] #5 Deterministic regression tests cover quiet work, routine transitions, Pub/Sub duplicate events, failed stages, cap stops, recovery and conflicting prior settings. Relevant platform CI passes without operating active experiments.
- [x] #6 mShogi AGENTS.md requires the shared mechanism for coordinators and workers. The campaign guide documents launch, interruption recovery, cleanup and durable operator-source protection.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Maintain the recovered notifier in shared dotfiles; install durable global instructions and service; integrate campaign entry points and approved sequences; verify fake-CLI regressions, fresh-chat resumption and platform CI; integrate and preserve the operator capability.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implemented the normal-command callback routing and immutable fixed-sequence controller. Reused the existing Pub/Sub subscriber, scientific result operations and owned resource cleanup. Review fixes cover stored-completion identity and nonzero failure exit. 56 focused controller, Pub/Sub and cleanup tests pass. No cloud job was started or modified. Remaining: platform CI, final smoke evidence, integration. Branch codex/msh-309-310-completion.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Integrated the shared callback into normal campaign commands and added immutable approved stage sequences, budget reservations, result retrieval and owned cleanup. Submission intent and explicit reconciliation avoid duplicate paid work. 56 focused tests and Linux/macOS/Windows learning CI passed (run 49302029758); changed-path checks and Backlog doctor passed. No active experiments changed. Guide documents host-offline recovery and estimated-cost limits.
<!-- SECTION:FINAL_SUMMARY:END -->
