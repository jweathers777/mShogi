---
id: MSH-304
title: Report Completed Depth for Classical Chess Training Labels
status: To Do
assignee: []
created_date: '2026-12-05T13:02:00Z'
labels:
  - model:medium
  - effort:medium
dependencies: []
priority: medium
type: bug
ordinal: 288000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The generic classical Chess data generator and chess_teacher query can pair a partial root score with the preceding completed search depth when a node limit interrupts the next iteration. Correct the semantics for future production and document the ordinary bounded-score provenance of the published classical assets.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Generic classical label production and chess_teacher distinguish the bounded search result from the score of the stated completed depth, and retain actual search work.
- [ ] #2 A reproducible node-limited history demonstrates the different scores and verifies the reported complete label against an independent depth-limited search.
- [ ] #3 Existing published bootstrap assets retain their immutable identities and documented interpretation.
<!-- AC:END -->
