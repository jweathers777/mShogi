---
id: MSH-310
title: Deliver experiment decisions to Codex without polling
status: To Do
assignee: []
created_date: '2026-12-14T12:08:00Z'
labels:
  - experiments
  - tooling
  - model:medium
  - effort:high
dependencies:
  - MSH-309
references:
  - https://learn.chatgpt.com/docs/non-interactive-mode
  - https://learn.chatgpt.com/docs/app-server
documentation:
  - >-
    backlog/docs/experiments/doc-5 -
    Cloud-experiment-monitoring-and-Codex-continuation.md
priority: medium
ordinal: 298000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Chu worker completed, but its idle parent reported the result only after John returned. The Chess parent repeatedly invoked a model to renew timed waits. Deliver the campaign handoff from MSH-309 to its named owner at a decision, failure, budget boundary or final analysis.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The operator can identify a pending handoff, receive a one-time notice and explicitly resume from its evidence. A permitted automatic path explicitly requests a turn for a known session with a fixed prompt and checkpoint reference. The operator can use the manual path when automatic delivery is unavailable.
- [ ] #2 A disposable-session test establishes which supported CLI, SDK or app-server route reaches the intended owner in this environment, including authentication, workspace, permissions and whether the desktop chat displays the turn. No active research chat is used for testing.
- [ ] #3 A simulated quiet job and routine transitions cause zero model requests from either coordinator or worker. A unique decision boundary produces one analysis request in the delivery test, including duplicate events. Busy or unavailable targets, restart and uncertain delivery preserve the handoff for recovery without blind retries.
- [ ] #4 Document the tested version, command, ownership and fallback, and how to verify the number of model requests separately from deterministic monitoring. The workflow requires no recurring model prompt.
<!-- AC:END -->
