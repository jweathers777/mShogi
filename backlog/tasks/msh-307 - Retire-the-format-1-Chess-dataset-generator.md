---
id: MSH-307
title: Retire the format-1 Chess dataset generator
status: To Do
assignee: []
created_date: '2026-12-10T21:02:00Z'
labels:
  - model:medium
  - effort:high
dependencies: []
ordinal: 292000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Use the packed self-play generator for new Chess data. Remove the obsolete generation path after the classical corpus conversion, while retaining the readers and deeper-search diagnostics that current campaigns use.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 New Chess generation has one supported CLI and worker path for packed shards.
- [ ] #2 Unused format-1 generators and native generation entry points are removed. Original learning assets can still be read and label-noise checks still use the correct replayed history.
- [ ] #3 Training documentation, fixtures and learning tests describe and verify the active paths.
<!-- AC:END -->
