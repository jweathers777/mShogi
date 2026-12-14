---
id: MSH-309
title: Run approved cloud experiment stages without a live coordinator
status: To Do
assignee: []
created_date: '2026-12-14T12:08:00Z'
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
documentation:
  - >-
    backlog/docs/experiments/doc-5 -
    Cloud-experiment-monitoring-and-Codex-continuation.md
priority: high
ordinal: 297000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Chess and Chu already use UID-filtered Pub/Sub waits and durable result objects. Campaign supervision and routine stage transitions still depend on a live model session or per-run scratch scripts. Give future campaigns a restartable, deterministic path from the existing approved plan through evidence, budget accounting and cleanup.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 An offline replay or fixture exercises submission, an idle interval, completion, result retrieval, routine validation and a preapproved next stage with zero model calls. The same path records a decision or final-analysis handoff at a designated boundary.
- [ ] #2 Durable campaign state identifies the approval, task and branch, exact job and stage, verified evidence or assets, spend and next authorized action. After a host outage, duplicate event or interruption around submission or result storage, the controller reconciles existing work and resumes without another paid submission or lost evidence.
- [ ] #3 Before dispatch, software checks spent funds, the conservative cost of active work and the next unit against the approved cap. It preserves the approved stopping and selection rules, stops safely when necessary, and protects the cap through a controller outage.
- [ ] #4 Tests cover a failed job, unexpected validation failure, exhausted budget and delayed cleanup. The handoff records partial evidence and verified cleanup or outstanding resources. A guide explains unattended operation, host-offline behavior and recovery for a new campaign.
<!-- AC:END -->
