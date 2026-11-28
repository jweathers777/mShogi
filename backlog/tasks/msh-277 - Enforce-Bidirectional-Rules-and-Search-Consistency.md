---
id: MSH-277
title: Enforce Bidirectional Rules and Search Consistency
status: Done
assignee:
  - '@codex'
created_date: '2026-11-27T12:34:00Z'
updated_date: '2026-11-28T21:31:00Z'
labels:
  - technical-debt
  - model:large
  - effort:high
dependencies: []
documentation:
  - docs/design.md
  - docs/development.md
priority: high
ordinal: 250300
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Make agreement between authoritative rules positions and optimized search positions a mechanical integration requirement. Build on MSH-254 and MSH-274, reusing the shared check selector, CI policy, and existing test coverage.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Evaluate the current pre-integration and CI policy and record which suites and cases it runs or misses for changes on either side.
- [x] #2 Changes to either position representation select and run the applicable differential and perft checks before integration and in CI, covering all six games and both Tenjiku profiles.
- [x] #3 Differential coverage checks complete legal actions, resulting positions, game-specific effects, and make/unmake restoration where applicable.
- [x] #4 Add relevant targeted regressions for any changed movement or transition semantics. Keep documented search-only approximations distinct from unintended rules divergence.
- [x] #5 Check-selection tests prove that changes on either side cannot silently omit the applicable checks.
- [x] #6 Reuse tools/checks.py, tools/ci_checks.py, and existing tests. Keep pre-commit hooks lightweight and avoid unnecessary repeated builds.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Reuse the workspace test run locally and the release search library in CI. Select native perft/conformance targets for rules, search and their fixture inputs. Run the ignored deep Chess perft cases for Chess and shared inputs. Test local and GitHub event selection for each game and document the evidence and search-only exceptions.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Audit at add9fc5. On either crate change the local workspace ran ordinary native and search tests. Routine CI ran the release search library only. Both skipped fixture-only edits and the ignored deep Chess divide and bitboard counts. Existing differentials cover complete actions, successors, game effects and make/unmake for all six games, including both Tenjiku profiles. Native evidence lives in core lib (Tori, Chu, Tenjiku), perft (Chess), shogi_legal and xiangqi_board. The separate deep Chess sequence walk and manual search benchmarks measure other properties.

Checkpoint on codex/msh-277-consistency. Added shared selection, native CI suites and tests covering each game and both changed sides. The selection tests pass; the first tooling run found a broken default Node installation. The integration run uses the available supported Node 24.21.0. Next, verify local and CI results, integrate and clean up.

Integrated 8c5370e. On macOS arm64, python3 tools/checks.py run --base origin/main passed formatting, Clippy, 1,176 workspace tests, the two additional release Chess tests, TypeScript, 578 frontend tests and 28 tooling tests. The debug runner marked 10 tests ignored, including the two run separately in release. Branch CI 46191057998 ran 157 ordinary search tests, 217 native tests and both deep Chess cases on Ubuntu. The release bitboard totals took 44 s. All three tooling jobs passed. https://github.com/jweathers777/mShogi/actions/runs/46191057998
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Either position implementation now selects native perft and search differentials for all six games and both Tenjiku profiles. The local workspace suite supplies ordinary coverage without a duplicate run. CI also checks native conformance and applicable deep Chess counts. Existing fixtures and search-only approximations passed with the same movement and transition semantics. All six criteria verified. Next task is MSH-278 (Evaluate Remaining Game History Specializations).
<!-- SECTION:FINAL_SUMMARY:END -->
