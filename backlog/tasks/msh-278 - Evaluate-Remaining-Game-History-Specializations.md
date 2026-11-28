---
id: MSH-278
title: Evaluate Remaining Game History Specializations
status: Done
assignee:
  - '@codex'
created_date: '2026-11-27T12:34:00Z'
updated_date: '2026-11-28T21:51:00Z'
labels:
  - technical-debt
  - model:large
  - effort:high
dependencies: []
documentation:
  - docs/design.md
priority: medium
ordinal: 250400
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow up MSH-252 by comparing the generic GameHistory with the specialized Shogi and Xiangqi history owners. Consolidate common operations where the resulting architecture is simpler.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Identify which differences follow from game rules, event semantics, storage strategy, or measured performance.
- [x] #2 Evaluate Shogi prefix replay and Xiangqi multiple-event commands.
- [x] #3 Share operations where it simplifies the architecture, retaining independently justified storage and event models.
- [x] #4 Verify unchanged rules, adjudication, transactional integrity, replay performance, and record semantics.
- [x] #5 Record the reasons for each retained specialization.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Measure live and validated-record prefix selection and native replay on deterministic games. Share the existing request and checkpoint-bound undo operations. Retain rules-owned command admission and prefix models, and remove redundant replay when slicing an already validated Shogi record. Verify against history, record, differential and perft tests and document the boundaries for Chess.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Release timings on Apple M1 Pro, Rust 1.99.1, 06dd1aa → 2d7255c. Median of three alternating pairs with the resource_admission walk and prefix probe. Shogi 256 (15,507 bytes): selecting 128 events in a validated record took 15.626 → 0.00754 ms; rebuilding a live prefix took 5.180 → 5.252 ms. Full native decode took 10.495 → 10.774 ms. Xiangqi 1000 (59,375 bytes): full decode 27.327 → 27.455 ms. Replaying 128 of 256 rejected count claims (256 of 512 events) took 84.958 → 84.916 µs. Probe, raw timings and check logs: gs://mshogi-experiments-216675633801/runs/msh-278/history-checks.tar.gz. No cloud compute; estimated storage/operations below US$0.01.

Live Shogi prefix replay rebuilds checks and occurrences without storing every local position. The 320-ply rule bounds the board history. Xiangqi retains exact per-event views and command endpoints because root admissions and individual commands can emit multiple events. Its checkpoint restores piece identities, warnings and the full command on undo. The architecture is documented in docs/design.md. MSH-280 records the Chess handoff.

Integrated through 5438ffd. The fresh review cleared the production changes. python3 tools/checks.py run --base origin/main passed formatting, Clippy, 1,176 Rust tests, TypeScript and 578 frontend tests. Ten Rust tests were ignored by default. The focused history, perft and cached-outcome checks passed. Routine CI passed search differentials and native rules perft/conformance at https://github.com/jweathers777/mShogi/actions/runs/46192943524. No rules or saved schema changed.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Five games now use one request type, and Shogi and Xiangqi use one checked undo operation. Validated Shogi record prefixes copy the admitted ledger. Playable Shogi prefixes and Xiangqi multi-event commands keep their rules-owned histories. Replay measurements, the workspace suite, CI and fresh review are complete. Next: MSH-280 (Reduce Unjustified Chess Specializations).
<!-- SECTION:FINAL_SUMMARY:END -->
