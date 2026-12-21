---
id: MSH-311
title: Revise research budgeting and design the Chu rules generalization study
status: Done
assignee:
  - '@codex'
created_date: '2026-12-21T20:53:00Z'
updated_date: '2026-12-21T21:07:00Z'
labels:
  - model:large
  - effort:high
  - learning
dependencies: []
priority: high
ordinal: 311000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Apply John's revised budgeting and supervision policy throughout mShogi. Reassess the cost and design of MSH-293.1 without authorizing or executing it.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Reconcile permanent instructions, shared procedures and safeguards for research cost, paid approval and unattended work. Check that the instructions remain discoverable.
- [x] #2 Use previous learning records to distinguish budget limits from scope and evidence. Preserve completed findings.
- [x] #3 Compare three costed designs for generalization across environments, combinations and unfamiliar rules. Recommend a specific bounded design and decide whether to include a value extension.
- [x] #4 Update MSH-293.1 and the research roadmap, keep experiments pending, and verify documentation, Backlog and applicable CI.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Review existing approvals and experimental records. Replace the standing spending allowance, reconcile operating instructions and add a lightweight check. Cost three withheld-rule studies, update Backlog and roadmap, verify and integrate.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Branch codex/msh-311-research-policy. John approved replacing the general spending allowance, planning policy, permanent supervision and MSH-293.1 design only. Updated instructions and operating docs, nine CI policy tests passed. Next complete retrospective, alternatives and roadmap, verify and integrate. No paid work.

Retrospective. No documented hard-cap truncation of the reviewed comparisons. In MSH-135.2 equal search work at 2k/8k nodes bought 723k/170k quiet rows from 2,885/562 families. Three one-seed fits of 15,625 updates and 128 paired families each were deliberate cost and scope choices. All 768 losses at $7.87 of $30 justify stopping those models. MSH-135.5 tested widths 64–1,024 and up to 62,500 updates. Two seeds improved offline choices but a 16-family screen yielded only 1/32 wins for the finalist. At $8.11 of $20 the small screen and unscreened later fit reflect scope, not exhaustion. More pairs could refine relative strength but have little adoption value. MSH-135.6 used the 32 saved histories, finding eight stable cases across seven families. MSH-135.7 used matched continued controls, two seeds and only 27 non-tied held forks. The confirmation gain of 0.05 points and weaker forks stopped play at $1.03 of $5. More variants of the same quiet histories would not supply missing consequential choices. DOC-7 has the detailed evidence.

MSH-135.8 priced a conservative 640-attempt feasibility stage because independent completion and continuation quality are unknown. It remains deferred, with no measured returns. MSH-292.2 reused narrow historical panels and one scramble per type under $0.02. MSH-292.3 ran the full 12 fits and all controls at $0.975 of $5. Two seeds and 2,048 updates limit conclusions to early learning. The inconsistent gains below 0.2% do not merit a longer repeat. MSH-55.6 Stage 4 is the clearest unresolved comparison. One 128M trajectory gained 3.65 points over 64M on 192 opening families (95% −0.63 to +7.93), at $12.42 of $20. If choosing a Chess supplier becomes important, another 192 independent families on the two fixed exports could reduce that half-width from 4.28 to about 3.03 points at similar variance. At the earlier $0.0105 per pair, 384 pairs cost about $4 before setup. This would test the exports, not seed robustness. No study reopened.

Branch codex/msh-311-research-policy. Proposed the four-seed, two-architecture study and updated the open tasks and roadmap. Next verify links, shared checks and public CI, then integrate. Use the existing NVM npm for the cross-platform runner check because Homebrew npm aborted.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Replaced the standing allowance with owner approval for paid work, decision-based planning ceilings and unattended supervision. Added an instruction check. The retrospective found no cap-truncated result in the reviewed comparisons. Recommend the four-seed MSH-293.1 rules-only design at US$3.22–15.46 with US$20 proposed cap, including up to 5.76M predictions. No paid work, training or research implementation. All experiments remain pending approval. Changed-path checks (30 tests), 242 local links and anchors, Backlog doctor and CI 50897927442 passed. The final budget and sampling clarifications changed only documentation and Backlog.
<!-- SECTION:FINAL_SUMMARY:END -->
