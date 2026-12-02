---
id: MSH-300
title: Batch Completion Wait Drops Other Jobs' Events
status: In Progress
assignee:
  - '@claude'
created_date: '2026-12-02T14:28:00Z'
updated_date: '2026-12-02T14:37:00Z'
labels:
  - tooling
  - experiments
  - bug
  - model:medium
  - effort:medium
dependencies: []
priority: medium
ordinal: 284000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
tools/experiments/gcp.py wait_for_completion acknowledges every event on the shared completion subscription that is not for its own job. When two controllers run at the same time, each one consumes the other's terminal event, and both wait until their campaign deadline (seen in MSH-299: two build controllers each waited about 1 hour for VMs that ran about 5 minutes). Make concurrent controllers safe without polling.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Two concurrent cloud controllers each receive their own job's terminal event and finish when their job finishes; a test covers interleaved events for two jobs
- [ ] #2 A controller never acknowledges a completion event that belongs to another job, and the fix adds no status polling loop
- [ ] #3 The 'Run one Batch controller at a time' rule is removed from docs/m5/classic-benchmark.md, and any other guide that describes the subscription is correct
<!-- AC:END -->
