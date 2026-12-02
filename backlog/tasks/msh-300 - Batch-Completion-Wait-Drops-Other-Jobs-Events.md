---
id: MSH-300
title: Batch Completion Wait Drops Other Jobs' Events
status: Done
assignee:
  - '@claude'
created_date: '2026-12-02T14:28:00Z'
updated_date: '2026-12-02T16:55:00Z'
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
- [x] #1 Two concurrent cloud controllers each receive their own job's terminal event and finish when their job finishes; a test covers interleaved events for two jobs
- [x] #2 A controller never acknowledges a completion event that belongs to another job, and the fix adds no status polling loop
- [x] #3 The 'Run one Batch controller at a time' rule is removed from docs/m5/classic-benchmark.md, and any other guide that describes the subscription is correct
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Live check: real Pub/Sub, two wait_for_completion threads on topic mshogi-batch-events (status faked, events published by hand, job b then a): each finished on its own event (19.0 s, 21.3 s); both private subscriptions deleted afterward. No Batch jobs, cost about US$0. Old shared subscription mshogi-pilot-completion is now unused and still exists; John may delete it.

John approved deleting the unused shared subscription projects/mshogi/subscriptions/mshogi-pilot-completion; deleted 2026-12-02. Topic mshogi-batch-events stays (per-job subscriptions use it).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
wait_for_completion now creates a private subscription per job on the notification topic, filtered on attributes.JobUID, and deletes it on exit (1 day expiry if leaked; reused on controller restart). Another job's event is never delivered, so never acknowledged; no polling added. A second status lookup after the subscription exists closes the gap before creation. The --subscription arguments were removed from batch.py, cloud_build.py and anchor_cloud. Docs updated (classic-benchmark rule removed, gcp-novice-setup, chess-anchor-method). Tests: new interleaved two-job test plus filter, restart and race tests; experiments and strength suites and tools/checks.py pass. Live Pub/Sub check passed. Follow-up for John: delete the unused subscription mshogi-pilot-completion if wanted.
<!-- SECTION:FINAL_SUMMARY:END -->
