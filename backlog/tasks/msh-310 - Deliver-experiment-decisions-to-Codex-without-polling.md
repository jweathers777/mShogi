---
id: MSH-310
title: Deliver experiment decisions to Codex without polling
status: Done
assignee:
  - '@codex'
created_date: '2026-12-14T12:08:00Z'
updated_date: '2026-12-14T13:58:00Z'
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
  - https://github.com/jweathers777/dotfiles/tree/neovim/codex-operator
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
- [x] #1 The recovered notifier and original four tests are maintained in dotfiles as shared operator source. The installed service, tests and instructions survive worktree cleanup and task retirement.
- [x] #2 Durable global Codex instructions apply to coordinators and workers across projects: arm a unique owned callback and checkpoint, end the turn, keep monitoring and approved transitions in software, and acknowledge the completion callback.
- [x] #3 The shared launcher supports local success, failure and interruption, and supervises cloud commands that wait on Pub/Sub. It records computation and delivery outcomes separately and never claims queue acceptance proves a resumed turn.
- [x] #4 Regression coverage establishes zero model requests through unattended work and routine transitions, followed by one addressed continuation request. Cover duplicate launch, restart, signals, cleanup errors, unavailable chats, uncertain delivery, failed resume warnings and acknowledgement races.
- [x] #5 A newly created chat with no historical context discovers the installed global mechanism, ends its launch turn, and automatically resumes in the same idle chat to consume and acknowledge its result. Record actual turn evidence on the installed client.
- [x] #6 Uncertain or unavailable delivery retains all results, sends no repeated model prompts, and has a non-model alert plus an explicit reconciliation path. Document the lack of a queue idempotency key and the limits of automatic recovery.
- [x] #7 Durable installation, cleanup protection and CI preserve the capability. A simple documented client-upgrade smoke verifies actual idle-chat resumption before an old installation is removed.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Maintain the recovered notifier in shared dotfiles; install durable global instructions and service; integrate campaign entry points and approved sequences; verify fake-CLI regressions, fresh-chat resumption and platform CI; integrate and preserve the operator capability.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Fresh projectless chat 01a274bc-29d0-76a3-8991-5eca98bdcd8a discovered the global instructions without prior discussion. Launch turn 01a274bc-29fe-7b83-a95c-fdeb92cd17ff ended before completion; exactly one callback turn 01a274bd-80d3-74d3-8884-f5a0ddb4c181 verified 42 and acknowledged delivery. CLI 0.174.0-alpha.17. A second smoke tests the permanent installation. Operator review defects fixed; 19 local tests pass.

Permanent installation passed fresh-chat smoke 01a274c7-9b6e-7e02-9245-8e8b3b5300e1: launch turn 01a274c7-9ba1-7972-8e68-86a83831b935 ended; exactly one callback turn 01a274c8-f281-7852-b92c-23902358bc22 consumed 42 and acknowledged. Operator CI passed Linux/macOS: https://github.com/jweathers777/dotfiles/actions/runs/49299824685 . Source 86d41d6 is integrated and pushed to dotfiles neovim; installed files match it. The real platform-CI wait also resumed this originating chat once after 547 seconds of deterministic monitoring; delivery acknowledged. No periodic model prompts were used.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Restored the recovered notifier as maintained shared operator source, integrated on dotfiles neovim at 86d41d6, and installed permanent tooling plus global instructions. All 19 tests and Linux/macOS CI passed. Two fresh chats and both real CI waits resumed their originating idle chats exactly once and acknowledged delivery. Source/runtime survived feature-worktree cleanup. Uncertain delivery keeps results and requires reconciliation rather than blind duplicate prompts; the shared guide includes the upgrade smoke. Verification evidence: gs://mshogi-experiments-216675633801/runs/MSH-310/completion-callbacks/.
<!-- SECTION:FINAL_SUMMARY:END -->
