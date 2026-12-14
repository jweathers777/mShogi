---
id: MSH-310
title: Deliver experiment decisions to Codex without polling
status: In Progress
assignee:
  - '@codex'
created_date: '2026-12-14T12:08:00Z'
updated_date: '2026-12-14T13:24:00Z'
labels:
  - experiments
  - tooling
  - model:medium
  - effort:high
dependencies: []
references:
  - https://learn.chatgpt.com/docs/non-interactive-mode
  - https://learn.chatgpt.com/docs/app-server
  - https://learn.chatgpt.com/docs/cli/reference#codex-queue
  - backlog/tasks/msh-211 - Git-History-Cleanup.md
documentation:
  - >-
    backlog/docs/experiments/doc-5 -
    Cloud-experiment-monitoring-and-Codex-continuation.md
priority: medium
ordinal: 298000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Restore the MSH-161 exit-to-chat notifier and its four tests from the MSH-211 pre-rewrite backup. The original source is at d84af1a6 under docs/m5/evidence/msh161. It delivered 36 completion prompts to the study chat. The installed CLI still supports codex queue. Keep one reusable helper for local Codex projects, with the campaign checkpoint and authorized owner supplied by the caller. A dummy command can qualify it independently of MSH-309.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 One maintained copy of the recovered helper and tests serves local Codex projects. Its normal launcher queues a fixed decision prompt and checkpoint reference to the specified owner on success or failure, records the separate computation and delivery outcomes, and preserves an explicit manual resume path.
- [ ] #2 The four original fake-CLI tests pass. Tests cover a quiet computation with zero model calls and no prompts before the decision, duplicate launch or redelivery, restart and uncertain delivery, including a zero CLI exit with a failed resume warning. Recovery avoids blind retries or duplicate analysis.
- [ ] #3 An opt-in current-version smoke in a disposable idle desktop chat observes the launching turn end and exactly one new turn consume the callback. Document the tested local daemon or server, loaded-session behavior, authorized permissions, busy or offline handling and the manual fallback. The test never targets active research.
- [ ] #4 Supply proposed global instructions for both coordinator and worker and a project handoff example. A full workflow check distinguishes deterministic waits from model requests during the quiet period. Document how to repeat the check after client upgrades. Apply project process changes only after John approves them.
- [ ] #5 John approved implementation on 14 December. Install durable global and mShogi instructions, integrate normal launch paths, and verify zero model requests during unattended local and Pub/Sub work and routine transitions. A newly created chat must discover the mechanism and actually resume once at the decision boundary. Cover interruption, restart, duplicate and uncertain delivery, unavailable chats, cleanup protection and a documented upgrade smoke test.
<!-- AC:END -->
