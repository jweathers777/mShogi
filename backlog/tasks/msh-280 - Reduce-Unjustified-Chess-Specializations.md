---
id: MSH-280
title: Reduce Unjustified Chess Specializations
status: Done
assignee:
  - '@codex'
created_date: '2026-11-27T12:34:00Z'
updated_date: '2026-11-28T22:13:00Z'
labels:
  - technical-debt
  - model:large
  - effort:xhigh
dependencies: []
documentation:
  - docs/design.md
  - docs/m5/shared-search-core.md
priority: medium
ordinal: 250500
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Review Chess exceptions across rules history, search roots, execution adapters, search coordination, protocols, limits, timing, and experiments. Build on MSH-252 and MSH-258 while retaining justified Chess behavior.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Inventory significant Chess-specific implementations and classify each by rules, protocol, measured performance, or another concrete technical constraint.
- [x] #2 Consolidate unjustified differences into existing shared implementations. Retain necessary semantics and performance optimizations and avoid generic complexity introduced only for symmetry.
- [x] #3 Verify correctness, supported protocol behavior, and playing strength with the applicable checks and measurements.
- [x] #4 Record the justification for remaining significant differences.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Compare Chess history, search, protocol and experiment contracts to their shared counterparts. Capture the predecessor internal-search replies and blunder observations, then run Chess directly in the shared synchronous engine session. Share exact prefix and search value handling where behavior agrees. Preserve UCI cancellation, root claims, records, time allocations and wire semantics. Compare candidate replies and timings, run required checks and affected process CI, then integrate.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Start from the history interfaces and specialization decisions left by MSH-278. Recheck the Chess-specific history inventory against those results before adding or extracting shared behavior. Use the rules and search checks from MSH-277 where applicable.

MSH-278 found three reusable pieces in game/history.rs: Request<Side, Command>, Authority for instance/node identity, and AppendGame for checkpoint rollback and bound undo. GameHistory assumes one restorable snapshot per command. Audit chess::Game (board steps and repetition) separately from ChessMatch (clock, claims and ordered match events) before choosing either abstraction. An immutable record can slice a validated ledger where each boundary has a known result. Reconstructing a playable prefix also requires the complete rules and match state.

Inventory. Board history needs the previous position, reversible-move flag and complete repetition index. An exercised claim consumes no board ply. ChessMatch also orders clock readings, offers and rejected commands. A shared command snapshot or bound undo would conflate these lifecycles. The bitboard, magic attacks, KPK table and tapered evaluation belong to the 64-square search. All games use the same alpha-beta loop. Chess root policy retains optional/current/intended claims, representability errors and selective-depth PVs. UCI needs asynchronous stop, infinite search, Hash and a board-move-only result. The internal child is already supervised and serial. Its Chess search now runs directly in the same retained session policy as the five other games. Canonical records share exact prefix dispatch. Generic decisions, scores, status conversion and time-limit construction now also serve Chess.

Retained bounds and measurements. Chess UCI permits depth 128, optional nodes and combined limits. Internal Chess analysis caps depth at 8 and nodes at five million. The five finite root adapters cap depth at 64 and PV length at eight; Chess reports board plies up to its selective depth plus a final claim. Fixed Chess movetime starts at private search, while a game-clock request charges setup. Other internal adapters charge setup and reserve validation time. Protocol 7 sends the whole Chess history; it lacks a typed admitted Chess suffix. Other games already have an atomic command/effect delta. The Chess match runner needs its separate timestamped match record to reproduce rejections, clocks and outcomes; it uses the common experiment scheduler and statistics. Current baseline zero-work round trips through a kept child cost 1.568 ms at start and 2.231 ms at 193 plies on M1 Pro. The full record is 10,338 request bytes for the latter. No measured need warrants a new Chess delta/transaction format.

Checkpoint on codex/msh-280-chess-specializations, based on 646cabe. The serial worker/poll path and redundant shape checks are removed. UCI and the playing algorithm retain their contracts. The frozen depth-4 blunder screen avoided 80/146 recorded mistakes, matching 19 reference moves. Next: compare all candidate observations, get fresh review, finish local and process CI checks and integrate.

Fresh review found that the experiment runner repeated Chess shape checks and accepted the Xiangqi-only Unresolved status on direct admission. The runner now uses the engine shape check and still admits every PV action and claim through ChessMatch. A regression checks refusal and exact preservation of the match. All 21 focused experiment tests passed. Next on codex/msh-280-chess-specializations: finish the workspace, signature, blunder and process checks. The first signature invocation supplied the benchmark positions field where the harness requires openings; repeat with the same 18 unmodified rows under its required field.

Release measurements, Apple M1 Pro, Rust 1.99.1, 646cabe vs b375c86. tools.strength.cli signature and blunders, depth 4 and 500,000 nodes. All 18 benchmark roots gave identical full results, including decisions, depth, selective depth, nodes, scores, stop reason and PV. All 146 development blunder rows were identical, with 80 avoided and 19 reference alternatives. Persistent internal-search, median of 41 timed zero-node replies: start 1.568 to 0.017 ms; 193-ply history 2.231 to 0.480 ms. This measures serial protocol overhead. Search policy and the clocked UCI path are unchanged, so no strength SPRT was applicable. Next: final checks, review confirmation and integration.

Integrated through 98f566e. Shared checks on the refactor passed formatting, Clippy, 1,177 workspace Rust tests, TypeScript, 578 frontend tests and both deep Chess perft cases. Ten Rust tests were ignored by default. Final review-fix lint and all 393 engine, runner and desktop-session tests passed (two ignored). Fresh review cleared b375c86. Branch routine CI passed for the cross-crate refactor (46194278244) and the review fix (46194549997). The changed worker/session passed the targeted process suite on Ubuntu, macOS and Windows (https://github.com/jweathers777/mShogi/actions/runs/46194293705). Local links in all five changed documents resolve. Probes, raw comparisons and check logs: gs://mshogi-experiments-216675633801/runs/msh-280/chess-checks.tar.gz. No cloud compute or VMs; estimated GCS cost below US$0.01.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The internal Chess process uses the shared engine session directly. UCI retains its asynchronous worker. All six games compare exact history prefixes, and the Chess engine, desktop and experiments share decision checks. The full deterministic results matched the predecessor on 164 sampled positions. Rules, protocol, process and desktop checks passed, including fresh review. Next is MSH-279 (Unify Square-Board Rendering).
<!-- SECTION:FINAL_SUMMARY:END -->
