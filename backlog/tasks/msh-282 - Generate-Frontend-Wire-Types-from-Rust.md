---
id: MSH-282
title: Generate Frontend Wire Types from Rust
status: Done
assignee:
  - '@codex'
created_date: '2026-11-27T12:34:00Z'
updated_date: '2026-11-28T23:10:00Z'
labels:
  - technical-debt
  - model:large
  - effort:high
dependencies: []
documentation:
  - docs/design.md
  - docs/development.md
priority: medium
ordinal: 250800
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Build on the shared frontend types from MSH-264 by making authoritative Rust definitions the source of generated TypeScript for the desktop serialization contract.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Generate TypeScript from authoritative Rust definitions wherever practical, covering serialized commands, snapshots, execution results, enums, game identities, and rules-profile identifiers as applicable.
- [x] #2 Generated types correctly represent Serde tagging, naming, optional fields, and game-specific variants.
- [x] #3 Frontend presentation types stay separate. Remove redundant handwritten wire definitions.
- [x] #4 Generation is deterministic and reproducible, and CI detects stale generated types.
- [x] #5 Use a maintainable generation mechanism and retain the existing serialization and frontend contract tests.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Read the desktop DTOs with Syn and Serde metadata in a standalone development tool. Generate the command input, snapshot, execution and identity declarations and keep runtime refinements in the frontend. Check the output on shared contract changes through the existing check policy. Verify the contract tests, deterministic output, stale detection, review and platform CI.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Generate wire types from the Rust definitions and module boundaries left by MSH-280 and MSH-281. Reuse the simplified square-board consumers from MSH-279 and the check infrastructure from MSH-277. Keep presentation types in the frontend.

Checkpoint on codex/msh-282-wire-types. The standalone generator reads the desktop, engine and core contracts with Syn and Serde derive metadata (both MIT/Apache-2.0). The UI and all 115 Rust frontend fixtures pass strict TypeScript. Generator Clippy and freshness pass. Next: fresh review, integration checks, required platform CI, and cleanup.

Review corrections on codex/msh-282-wire-types: model omitted Chess claim inputs separately from required nullable output, forbid inactive snapshot payloads and include the Tori command. RulesProfile IDs and each generic engine result now follow the actual Rust definitions. All 115 frontend fixture literals and direct negative type checks pass. Next: confirm review and rerun the selected integration and platform checks.

Verified a8ee6bb against claim 1757fd4. On macOS arm64, python3 tools/checks.py run --base origin/main passed formatting, Clippy, 1,177 Rust tests (10 ignored), TypeScript with 115 Rust fixture files, 578 frontend tests and 29 tooling tests. Both frontend bundles and fresh review passed. Two writes were byte-identical; edited output, a new Rust field/profile and a changed engine association each failed the stale check. Routine CI 46199253873 passed after a canceled runner was retried. All three tooling jobs passed in 46198890163. The actual frontend and host steps (8 ordinary and 16 verification tests per OS) passed on Ubuntu, macOS and Windows: https://github.com/jweathers777/mShogi/actions/runs/46199254371. No Batch jobs. Local check logs: gs://mshogi-experiments-216675633801/runs/msh-282/checks.tar.gz (storage under US$0.01).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The desktop now generates TypeScript commands, snapshots, observations, game identities and profile IDs from Rust. Components use the generated contract and keep active-game and control refinements in TypeScript. Routine CI rejects stale declarations and checks actual Rust fixture literals. All five criteria and the fresh review passed. Next is MSH-283 (Reconcile Documentation with Current Implementation).
<!-- SECTION:FINAL_SUMMARY:END -->
