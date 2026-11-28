---
id: MSH-281
title: Decompose Large Modules by Responsibility
status: Done
assignee:
  - '@codex'
created_date: '2026-11-27T12:34:00Z'
updated_date: '2026-11-28T22:40:00Z'
labels:
  - technical-debt
  - model:large
  - effort:high
dependencies: []
documentation:
  - docs/design.md
priority: medium
ordinal: 250700
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Review large production modules including desktop-session game_session.rs and lib.rs, Tauri main.rs, search alphabeta/mod.rs, console protocol.rs, and engine adapter.rs. Extract responsibilities that have clear ownership and simplify the remaining structure.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Identify coherent responsibilities and extract cohesive, reusable modules with narrow interfaces and clear ownership where useful.
- [x] #2 Keep interfaces as private as practical. Avoid size targets and relocations that leave the same complexity.
- [x] #3 Review traits, macros, and abstraction layers for unnecessary indirection, coupling, or superficial sharing. Simplify or remove abstractions that increase maintenance cost.
- [x] #4 Preserve behavior, performance, and applicable test coverage.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Use one game-tagged session through desktop admission, installation and live play. Give runtime identity and snapshot projection distinct owners. Hide the console mailbox and retained table behind its search worker, and unify the Tauri verification window menu with its resize presets. Preserve wire and search behavior. Run the shared gate, affected host, persistence and process suites, and fresh review.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Re-inventory the named modules after MSH-278, MSH-280 and MSH-279. Chess consolidation can remove work in the engine adapter, console protocol, search core and desktop session before decomposition. Extract responsibilities from the resulting code and leave wire generation to MSH-282.

Inventory after MSH-278/280/279: the desktop has parallel installed and worker game enums plus repeated stop/install dispatch. game_session mixes snapshot projection with commands. The console adapter reaches into its worker lock. Tauri duplicates verification preset metadata across the menu and callback. Alpha-beta shares private per-ply buffers, PV and history across main search and quiescence; a file split alone adds no owner. EngineGame and the five-game result validator serve independent protocol, desktop and runner consumers; Chess retains its matched claim/PV semantics. Wire generation belongs to MSH-282.

Checkpoint on codex/msh-281-decompose-modules: admission and installed state now use ActiveGame; runtime metadata belongs to the controller. Snapshots, console worker ownership and verification window presets have separate owners. All 196 desktop session tests with verification and 8 console unit tests passed. Next: fresh review, compare fixed-work protocol output, run the shared gate and targeted CI, integrate.

Release comparison on Apple silicon, 504006f vs 7a77b4c, USI and Xiangqi UCI go depth 3 nodes 50000. Each of six positions returned the same depth, nodes, score, PV and move in five alternating pairs. Median total time across the three positions per game: Shogi 9.229 to 9.236 ms, Xiangqi 15.440 to 15.482 ms. All 159 generated desktop fixtures matched byte for byte. The fresh review cleared the diff. On codex/msh-281-decompose-modules the remaining work is to finish the shared and cross-platform checks, then integrate.

Integrated through 0e57dfa. The shared gate passed formatting, Clippy, 1,177 Rust tests (10 ignored by default), TypeScript, 578 frontend tests and both host configurations (8 and 16 tests). Routine CI 46196766377 passed search differentials, rules perft and deep Chess perft. The targeted test steps passed on Ubuntu, macOS and Windows in process run 46196788085, persistence run 46196785920 and host run 46196790501. No Batch jobs or VMs. The comparison script, raw samples and check logs are at gs://mshogi-experiments-216675633801/runs/msh-281/checks.tar.gz (estimated GCS cost below US$0.01).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
One game-tagged session now passes through desktop admission and installation. The controller owns runtime identity, and the session projects snapshots separately. The console worker owns cancellation, completion and the timed search table. The verification menu and resize handler use one set of window sizes. All four criteria passed review and checks. Next is MSH-282 (Generate Frontend Wire Types from Rust).
<!-- SECTION:FINAL_SUMMARY:END -->
