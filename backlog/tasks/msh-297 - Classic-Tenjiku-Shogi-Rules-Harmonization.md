---
id: MSH-297
title: Classic Tenjiku Shogi Rules Harmonization
status: In Progress
assignee:
  - '@claude'
created_date: '2026-11-29T14:18:00Z'
updated_date: '2026-12-01T19:00:00Z'
labels:
  - tenjiku
  - rules
  - harness
  - model:large
  - effort:xhigh
dependencies:
  - MSH-294
  - MSH-295
documentation:
  - docs/m5/strength-harness.md
  - docs/m5/strength-roadmap.md
priority: medium
ordinal: 281000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
On classic-benchmark, harmonize classic Tenjiku Shogi with both current ratified Adams and Muller profiles while retaining the historical search and evaluation techniques and parameters. Begin with whichever profile is closest to the historical implementation, then add the other with shared behavior where possible.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Compare original rules with both current profiles and independent fixtures, including setup, promotion, compound and area moves, igui, Fire Demon burns and suicide effects, ranked jumping generals, Heavenly Tetrarch, Lion Hawk and Free Eagle behavior, royal/bare-royal conditions and repetition. Record differences and minimal reproductions; choose implementation order from this evidence.
- [ ] #2 Correct rules-dependent move generation, validation, make/unmake, captures, state identity and terminal behavior throughout the classic search as needed. Provide explicit immutable Adams/Muller selection and preserve the original internal representation where possible. Do not change current product rules, create another profile, or restrict either engine's legal moves.
- [ ] #3 Preserve historical search algorithms, pruning, ordering, evaluation terms/weights, quiescence strategy and TT policy. Explain individually any strictly rule-required edits in search/eval files (e.g. interpreting a newly legal action or rule-dependent state). Do not tune, optimize or fix unrelated historical search defects without separate approval.
- [ ] #4 Establish equivalence for each profile using independent rules fixtures, perft, differential legal-action sets, successor-state and make/unmake checks, seeded full-history replays and terminal tests. Include multi-leg captures, incidental burns, promotions, profile-specific cases and relevant rules-sensitive search paths. Current ratified rules and independent fixtures govern, not the classic engine.
- [ ] #5 Verify lossless protocol translation and state synchronization in representative matches in both colors for each profile. Resolve known mismatches; do not accept systematic incompatible game exclusions, substitute moves or silently reinterpret actions. If full harmonization is blocked, record evidence and seek John's decision rather than waive a profile.
- [ ] #6 Compare fixed-depth observations on unaffected positions with the interface-ready classic reference where meaningful; explain legitimate rules-induced changes. Obtain independent review of the classic diff for rules correctness and preservation of search/evaluation. Run applicable tests and record verified classic commits and current rules references on main using the cross-branch workflow. Coordinate overlapping shared C++ changes with MSH-296 and recheck affected games after integration.
<!-- AC:END -->
