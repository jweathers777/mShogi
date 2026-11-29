---
id: MSH-275
title: Use the Current Byoyomi Period in USI Overtime
status: In Progress
assignee:
  - '@codex'
created_date: '2026-11-26T18:33:00Z'
updated_date: '2026-11-29T08:02:00Z'
labels:
  - console
  - protocol
  - model:medium
  - effort:medium
milestone: m-6
dependencies: []
priority: medium
ordinal: 249000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Account for the current USI byoyomi period when main time runs out. The MSH-256 review reproduced the existing behavior with go btime 0 wtime 0 byoyomi 500 from startpos: the Fischer allocator capped spending at zero remaining main time and returned a depth-zero, zero-node move after about 2 ms.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 With zero main time and a positive byoyomi period, the timer assigns usable thinking time within the current period and leaves a response margin.
- [ ] #2 Tests cover the transition to overtime on both sides, zero main time with and without a period, and ordinary Fischer and fixed-work controls.
- [ ] #3 The USI protocol guide describes the current-period behavior and a real process test verifies a native legal bestmove within the period.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Allocate the current USI byoyomi period when the moving side has no main time, using the existing response reserve.
2. Verify both sides and the zero-period case alongside existing Fischer and fixed work tests. Add an actual USI process regression and update the guide.
3. Run repository checks and targeted release process CI before integration.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
On codex/msh-275-byoyomi, the new unit regression reproduced the original 0 ns budget for a 500 ms period. The overtime fix, unit coverage, real USI process test and guide are in place. All 9 console unit and 14 USI process tests passed locally. Next: complete repository checks and targeted release process CI, then integrate and clean up.

Candidate 114e549 passed the required Mac check command (format, workspace Clippy and 1,179 tests, 10 ignored), Backlog doctor and guide links. In a separate local debug process run, Sente returned 5i5h in 445.9 ms and Gote returned 5a5b in 340.4 ms. Branch codex/msh-275-byoyomi. Next: verify all three release process jobs at https://github.com/jweathers777/mShogi/actions/runs/46240211161, then integrate.
<!-- SECTION:NOTES:END -->
