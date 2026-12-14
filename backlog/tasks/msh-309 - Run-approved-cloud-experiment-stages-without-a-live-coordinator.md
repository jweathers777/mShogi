---
id: MSH-309
title: Run approved cloud experiment stages without a live coordinator
status: In Progress
assignee:
  - '@codex'
created_date: '2026-12-14T12:08:00Z'
updated_date: '2026-12-14T13:24:00Z'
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
- [ ] #1 A future campaign can run a preapproved sequence through its normal entry point with zero model calls during a quiet interval and a routine transition. It uses the current Pub/Sub wait, result retrieval and validation paths and emits one actionable handoff at a designated review, unexpected failure, budget boundary or final analysis.
- [ ] #2 The existing campaign records identify approval, task and branch, exact job and stage, verified evidence or assets, spend and next authorized action. Recovery after a host outage, duplicate event or interruption around submission or result storage reconciles prior work without another paid submission or lost evidence.
- [ ] #3 Dispatch accounts for spent funds, conservative active commitments and the next unit. The approved spending cap, stopping rule and selection rule hold through a controller outage. Failed validation or a budget stop preserves partial evidence and records verified cleanup or outstanding resources.
- [ ] #4 A deterministic test covers a quiet period spanning multiple former coordinator wait intervals, approved stage completion, failure, a cap stop and recovery. The guide explains the campaign entry point, host-offline behavior and explicit resume action. A test double can receive the handoff independently of any Codex installation.
- [ ] #5 John approved implementation on 14 December. Install durable global and mShogi instructions, integrate normal launch paths, and verify zero model requests during unattended local and Pub/Sub work and routine transitions. A newly created chat must discover the mechanism and actually resume once at the decision boundary. Cover interruption, restart, duplicate and uncertain delivery, unavailable chats, cleanup protection and a documented upgrade smoke test.
<!-- AC:END -->
