---
id: MSH-275
title: Use the Current Byoyomi Period in USI Overtime
status: Done
assignee:
  - '@codex'
created_date: '2026-11-26T18:33:00Z'
updated_date: '2026-11-29T08:11:00Z'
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
- [x] #1 With zero main time and a positive byoyomi period, the timer assigns usable thinking time within the current period and leaves a response margin.
- [x] #2 Tests cover the transition to overtime on both sides, zero main time with and without a period, and ordinary Fischer and fixed-work controls.
- [x] #3 The USI protocol guide describes the current-period behavior and a real process test verifies a native legal bestmove within the period.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Allocate the current USI byoyomi period when the moving side has no main time, using the existing response reserve.
2. Verify both sides and the zero-period case alongside existing Fischer and fixed work tests. Add an actual USI process regression and update the guide.
3. Run repository checks and targeted release process CI before integration.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
On codex/msh-275-byoyomi, the new unit regression reproduced a 0 ns budget for a 500 ms period. The targeted Mac console and USI suites passed with the fix (23 tests). In a separate debug process run, Sente returned 5i5h in 445.9 ms and Gote returned 5a5b in 340.4 ms.

Candidate 114e549 passed the required Mac check command (format, workspace Clippy and 1,179 tests, 10 ignored), Backlog doctor and guide links.

Release process CI passed on Ubuntu 24.04, macOS 15 and Windows 2022 at https://github.com/jweathers777/mShogi/actions/runs/46240211161. All three ran the Python strength-tool tests and release engine, runner and console suites, including both new byoyomi regressions. Branch push CI also passed (run 46240210934).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
When the moving side reaches zero main time, USI uses its current positive byoyomi period and reserves time to send the move. The guide describes the transition. Workspace checks passed locally and release process CI verified searched legal moves within 500 ms on both sides across Ubuntu, macOS and Windows. No follow-up needed. Next approved task is MSH-290.
<!-- SECTION:FINAL_SUMMARY:END -->
