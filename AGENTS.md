# mShogi agent instructions

These instructions apply to every coding agent (Claude Code, Codex and others).
The repository and its Backlog are the complete project state. A new session
must be able to start the next task without chat history and without help.

## The project

- mShogi is a Rust engine and desktop application for six games: Chess,
  Standard Shogi, Xiangqi, Tori Shogi, Chu Shogi and Tenjiku Shogi. It is not
  released. John is the sole owner.
- Product requirements: `docs/design.md`. Game behavior: the rules in
  `mshogi-core`, following the selected rules profiles in `docs/rules/`.
- Never change a game rule, drop a game, or loosen a rules test to make code
  pass. Write the problem and a proposed decision in the task and ask John.

## Start a session

1. Run `git status`, `git branch`, `git worktree list`. Do not touch another
   worker's branch, worktree or uncommitted work.
2. Choose the work, in this order:
   - the task John named;
   - your own task that is In Progress;
   - the first task from `backlog task list --status Ready --ready --plain`
     that has no assignee and no `needs-john` label. Highest priority first.
3. Claim it before you change code: on `main`, set yourself as assignee, set
   the status to In Progress, commit the claim and push `main`. Then create the
   task branch from that commit. Skip any task that another worker claimed.
4. Read the task, the code that it changes, and the parts of `docs/design.md`
   that apply. Also read every document that John, the task or the design
   tells you to read. You do not have to read all of `docs/`.

## Do the work

- Branch from `main` as `<agent-name>/<task-id>-<short-name>`, for example
  `claude/msh-205-tori-selectivity` or `codex/msh-205-tori-selectivity`. A
  small documentation change can go directly on `main`.
- Commit checkpoints and handoffs locally on the task branch. Push a task
  branch only when a required step needs the commit on the remote, such as a
  GitHub Actions check. Push `main` after integration.
- Make engineering decisions yourself. Use measurements to decide. Recommend a
  specific design when comparing research budgets. Do not wait for John on
  routine engineering choices.
- Ask John only about: game rules or product behavior, approval of paid
  experiments or changes to their scope or cap, destructive Git operations
  (history rewrite, force-push, deletion of a branch that is not yours), and work outside the task.
- How to ask John:
  - If John is active in your conversation, ask him there. Record the question
    and his answer in the task notes.
  - If he is not active, or does not answer: write the question and your
    recommendation in the task notes, add the label `needs-john`, commit the
    update locally, and send a notification if your environment can. Then
    continue with other work.
- If you find work outside the task, create a new task. Do not expand the
  current task.

## Engineering quality

- Share behavior when doing so reduces the cost of future changes. Use a
  common function, type or implementation when it makes ownership clearer.
  Introduce layers, traits or macros only when they serve a purpose beyond
  removing superficial repetition.
- Simplify or remove abstractions that add more complexity than they remove.
  Keep specialized implementations where correctness, game-specific semantics
  or measured performance justify them.
- Write code that is consistent with the code around it: naming, module
  layout, error handling, test style and documentation comments. Read the
  nearby code before you write. Do not copy a pattern that this file says to
  remove, such as duplicated per-game modules.
- Build the simplest thing that works. This application has not been released.
  There are ZERO backward-compatibility obligations for saved-game files,
  internal APIs, external APIs, protocols, schemas or any other interface unless
  John explicitly names an exception. Do not retain obsolete readers, converters,
  adapters, fields, code paths or tests to support earlier development versions.
  Update current callers and fixtures when an interface changes. Existing code,
  documentation or earlier agent promises do not create a compatibility duty.

## Checks

Install the repository hooks with `python3 tools/checks.py install-hooks` during
setup. Before integration, run `python3 tools/checks.py run --base origin/main`.
The shared command selects mechanical checks from the changes; hooks run only
fast staged checks, with no builds or tests. Setup, prerequisites, explicit suites
and CI use are in [docs/development.md](docs/development.md#checks-and-git-hooks).

During implementation, use focused checks after meaningful changes. Do not repeat
checks after every save or commit. Reuse earlier results when later changes have
not invalidated them. Documentation-only and Backlog-only changes need content,
link and task checks, not product builds or tests.

Also, by type of change:

- **Rules (`mshogi-core`):** run perft and tests whose expected results come
  from the rules, not from running the code. External engines are not rules
  oracles.
- **Rules and search consistency:** changes to either the authoritative rules
  positions or the optimized search positions require the applicable perft and
  differential checks before integration. Add targeted regression coverage when
  movement or transition semantics change. Preserve documented search-only
  approximations and distinguish them from unintended rules divergence.
- **Engine strength:** run the blunder suite and an SPRT match against the
  frozen predecessor at a fast time control. This match has standing
  authorization only when it incurs no charges. Keep a change only when it wins, or when it is neutral and
  makes the code simpler. Faster search is not stronger play. Node counts
  and PVs do not have to stay the same.
- **Platform-sensitive code** (processes, files and persistence, Tauri,
  toolchain, dependencies): run CI on the affected operating systems. Full
  three-platform and packaged GUI checks are for releases only.
- **Review:** rules changes, saved-format changes and large refactors get one
  review by a fresh agent session or subagent, given the diff and the task.
  Fix the real findings. Other changes need no separate review.

Use the heavy-compute rules below when checks need substantial resources.
Report what passed, what failed and what did not run. Do not mark a task Done
while a required check is unresolved.

## Research budgeting

This policy applies to all computational research across mShogi, including
diagnostics and competitive tests. It applies to every coordinator, worker,
tool and chat. Minimize the total cost of obtaining a useful answer. Include
compute, retrieval, storage, infrastructure, engineering time, ChatGPT and
Codex capacity, elapsed time and the risk of repeating inconclusive work.

1. Define the decision and the experiment that can answer it. Justify coverage,
   controls, independent sample size, statistical power and duration.
2. Estimate work, elapsed time and costs. State the assumptions and uncertainty.
3. Remove waste while preserving the quality of the evidence.
4. Identify modest increases in spend that would materially improve the answer.
5. Recommend the best overall balance. Prefer one coherent campaign with
   conditional stages and deterministic stops when this saves repeated design,
   implementation and supervision. Avoid both undersized and excessive studies.
6. Propose a hard total cap with contingency. State what can stop early.

| Default planning ceilings | US dollars |
|---|---:|
| Diagnostic investigation | $5 |
| Small training experiment | $10 |
| Substantial architecture experiment | $25 |
| Competitive evaluation campaign | $30 |
| Major research campaign | Cost and propose individually |

These guidelines confer no spending authority and set no spending target.
Use a smaller or larger proposal when justified. Never force a study into a
category or cut useful work just to fit a guideline.

Paid experiments require John's explicit approval of scope and hard cap
before the first charge. Record that decision in Backlog. An existing approval
covers its stated stages across chats. Unused funds cannot expand scope.
Count cumulative charges across all workers, including failed attempts,
retries, builds, storage, transfer, validation and cleanup. State retention
costs and their time horizon separately. Bound approved work in software even
when the coordinator is offline. Follow the [campaign guidance](docs/m5/experiments.md#planning-and-supervision)
and the checkpoint rules below.

## Heavy compute and run data

- Launch unattended computations through `~/.local/bin/codex-computation` and
  use a unique job ID, the originating decision owner’s chat UUID and a durable
  checkpoint. Verify `armed: true` before ending the turn. Read the shared guide at
  `~/.local/share/codex-operator/README.md`. This applies to workers and coordinators.
- When only computation remains, both coordinator and worker end their turns.
  Deterministic software handles
  monitoring, approved transitions, retrieval, validation, budget checks and
  cleanup. Route one completion callback to the originating decision owner.
  Never poll through a model, repeat waits, renew timeouts or schedule model
  prompts to keep a job alive. On delivery, read the outcome, acknowledge
  with `codex-computation ack ID` and decide the next action. Reconcile
  interruptions and uncertain delivery before retrying.
- Keep the shared launcher and its tests as maintained operator source. Cleanup
  of experiments or documentation must preserve it. Verify actual idle-chat
  resumption after a client upgrade or launcher migration.

- John's Mac is not for heavy compute. A job that uses many cores for more than
  a few minutes runs on Google Cloud Batch through `tools/experiments/gcp.py`,
  with one machine type per comparison. Check that the VMs are deleted after.
- Build container images with Google Cloud Build (`gcloud builds submit
  --tag <Artifact Registry path>`), and pin them by `@sha256:` digest. Do not
  run Docker Desktop or `docker build` on John's Mac.
- After each completed batch or other normal checkpoint, compare actual or
  conservatively estimated spend, the cost of active work, and the cost of
  the next useful unit of work with the approved cap. If the task may run out
  of budget before it reaches its stopping condition, tell John as soon as the
  forecast shows this. Give the spend so far, what the current cap can finish,
  and the proposed higher total cap with the additional work it buys. Continue
  work that fits within the current cap while you wait for a decision.
- If the next useful unit cannot fit, stop dispatching work. Finish and verify
  active work that fits within the cap. Use the existing safe stop procedure
  if active work could exceed it. Upload completed evidence, verify cloud
  cleanup, and commit a handoff on the task branch. Record the cost, current
  result, remaining work, and exact resume point, such as the next unused seed
  or training checkpoint. Leave unfinished work In Progress. If John increases
  the cap, resume from that point and reuse the verified results.
- Never commit run output: game records, logs, JSON reports, screenshots,
  archives. Write it under `runs/` (ignored by Git). Upload what can help a
  later diagnosis to `gs://mshogi-experiments-216675633801/runs/<task-id>/`.
  A lifecycle rule deletes objects under `runs/` after 60 days. Delete local
  run data when the task is integrated.
- Learning assets (training datasets, model checkpoints, exported models and
  generation records) are not run output. Keep them in durable storage outside
  `runs/`, at the location and with the retention that
  `docs/m5/learned-evaluation.md` gives. Never keep a learning asset only under
  `runs/`.
- In the task notes, record a short result: the commits compared, the command,
  the machine, the result (for example SPRT wins/losses/draws and Elo
  estimate), the cost and the GCS path.

## Keep experiments simple

- Before a cloud campaign, write one short feasibility check in the task: from
  earlier runs or arithmetic, show that each game can finish within its node,
  clock, ply, wall and job limits, and give the projected cost. Do not start a
  run that this check cannot pass.
- Start with the tool defaults and the method of the earlier games (for example
  Tori and Chu). Use measured limits and conservative bounds for approved work. Do not
  shorten a limit to fit a self-chosen schedule.
- Respect approved scope, cost limits, scientific stops and any SPRT parameters. Do not add
  protocol freezes, sentinels, rendezvous waits, receipt files, per-allocation
  cost bounds or allocation counts as routine paperwork. Never select
  results by score. Apply the approved sampling and stopping rules.
- If a run fails because of a setting, correct it and rerun affected work
  within the approved scope and remaining budget. Keep
  the failed run in the notes in one line. Do not treat a wrong setting as a
  result.
- If the engine or the harness causes the failure (for example no move, or a
  game that cannot start), it is a bug. Fix the code or create a task. Do not
  document the defect as a caveat, and do not design the measurement around it.
- Keep task notes short: one entry per run with the fields above, a handoff,
  and the final summary. Do not record hashes, receipts or reconciliation
  details that `runs/` or GCS already hold.

## Finish

1. Merge `main` into the branch. Before integration, review the final diff
   against the relevant design, rules, architecture and user documentation.
   Update affected documentation. Review only the applicable documents and
   keep task reports in Backlog. Complete the required checks on the code to be
   integrated, reusing earlier results where subsequent changes have not
   invalidated them. Then merge the branch into `main` and push.
2. Check the acceptance criteria that have evidence. Write a final summary of a
   few lines: what changed, why, results, follow-up tasks. Set the status to
   Done only when the applicable documentation is correct.
3. Clean up everything that you created: your feature branch, your worktree
   with its build output, temporary files, local run data and local caches.
   Disk space must not grow silently. Keep temporary files in one place that
   you can delete (`runs/` or your tool's scratch directory).

At each checkpoint, commit the work and a handoff note on the local task
branch. In the note, record what is done, what is next, and the branch name.
If you stop before the task is done, commit the latest handoff and leave the
task In Progress.

## Tasks

- Use the Backlog CLI for Backlog changes. Exception: when John explicitly
  permits an agent to add or change tickets, and the agent cannot run the CLI
  (for example a web chat with repository access), it edits the Backlog
  markdown files directly. It copies the format of a current task file in
  `backlog/tasks/`: file name `msh-<id> - <Title-With-Dashes>.md`, the
  frontmatter fields, and the section markers. A new ID is one more than the
  highest ID in `backlog/tasks/`, `backlog/archive/` and `backlog/drafts/`. A
  subtask ID is `<parent>.<n>`. The next agent with CLI access runs
  `backlog doctor` and corrects what it reports.
- A new task has a title, a goal of one to three sentences, and acceptance
  criteria that say when it is done. Add notes only when they help the next
  session.
- Add a dependency only on a task that directly blocks it.
- Status To Do means the task is not yet approved or defined well enough for
  implementation, including work waiting for John's choice.
- Ready means the task is approved for implementation. Keep it Ready when an
  unfinished dependency blocks it. Select tasks whose dependencies are satisfied
  with `backlog task list --status Ready --ready --plain`. Completing a dependency
  makes a Ready task eligible without a manual status change.
- When John defers or releases a task, set the status to match. Do not use
  To Do solely because a dependency is unfinished.
- When a decision of John's replaces a task's goal or acceptance criteria,
  rewrite them to match at once. Do not leave obsolete criteria that no one
  can check.
- Refer to a task by ID and title, for example "MSH-205 (Tori Selectivity
  Round)".

## Agent level

Each open task has two labels that recommend the agent for the work:
`model:large|medium|small` and `effort:low|medium|high|xhigh|max`. The
labels describe the capability and reasoning depth the task needs, independent
of the agent tool or model provider.

| Capability tier | Use for |
| --- | --- |
| `model:large` | Rules, search and evaluation design, cross-crate refactors, reviews, research |
| `model:medium` | Bounded engineering with clear criteria in one or two areas |
| `model:small` | Mechanical edits: renames, small fixes, simple regeneration |

Choose effort by how much judgment and how many steps the task needs: `low`
for one obvious change, `medium` for routine work, `high` for multi-step
engineering, `xhigh` for design or broad review, `max` for open research.
When you create or split a task, add both labels. Change them only with a
reason in the notes.

Use [agent selection](docs/agent-selection.md) to map these labels to the
models and settings available in the chosen tool. More reasoning effort does
not establish a higher model capability. Keep the task labels when access is
limited; record any selection fallback in the task notes.

**Coordinator.** When John tells a coordinator session to start a task:

1. Read the task (`backlog task view <id> --plain`). If a label is missing,
   choose it with this section, add it, and say so.
2. Start one subagent (or new session) with the selected model and effort, in
   its own worktree. Give it the task ID and this instruction: "Do this task
   by AGENTS.md: claim it, do the work, run the checks, integrate, write the
   final summary, clean up. Report what changed, check results and anything
   for John." The subagent asks John's questions through the coordinator.
3. If the tool cannot set the model or effort for a subagent, use the
   nearest available setting and tell John.
4. Check the subagent's result (task status, criteria, commits on `main`)
   before you report to John. If the subagent stopped because the work is
   above its capability, use a more capable available model and record the
   change in the task notes. If none is available, record the limitation and
   a handoff; do not lower the task's capability label to fit current access.

The coordinator does not do the task work itself.
Run the coordinator itself at `model:medium`, `effort:medium`. Use
`model:large`, `effort:high` for a planning session (ticket review, process
changes, order of work) or to analyze a design or rules question before
John decides.

## Documentation

- `docs/` holds durable knowledge: the design, rules profiles, how-to guides,
  and a short design note when a technique is worth explaining (for example how
  the Lion or the Fire Demon is generated).
- `docs/` does not hold task reports, verification records, reviews of
  reviews, or run data.
- Only John can change the process. Do not change this file on your own
  authority. Propose a change to John; when he approves it, edit the rule in
  place. Do not add dated direction blocks. Git keeps the history.

## Engine strength program

Each game follows the same steps: strength harness, selectivity round,
evaluation round, reference-ladder anchor, blunder screen, then a stop
decision. The target is competent play without obvious blunders, from
classical techniques, as a baseline for later learned evaluation. See
`docs/m5/strength-roadmap.md`. Games after Xiangqi use no external opponents.
Texel tuning of evaluation weights is allowed. Learned (neural-network)
evaluation follows the learned-evaluation program in
`docs/m5/learned-evaluation.md`, Chess first (MSH-55). Every paid experiment, substantial training
campaign or formal strength qualification needs a proposal that John approves.

## Code defaults

- Stable Rust. No `unsafe` in product code.
- Rules and search do not depend on UI, console I/O or Python.
- All six games stay in the design.

## Communication

- Use ASD-STE100 Simplified Technical English.
- End a session with: what changed, check results, and the next task.

<!-- BACKLOG.MD GUIDELINES START -->
<!-- backlog.md-instructions-version: 1.55.3 -->
<CRITICAL_INSTRUCTION>

## Backlog.md Workflow

This project uses Backlog.md for task and project management.

**At the beginning of each conversation in this project, run `backlog instructions overview` before answering or taking action. Re-read it only if you have not read it yet in the current conversation.**

Use the overview to decide whether to search, read, create, or update Backlog tasks.

Before task lifecycle actions, read the matching detailed guide:
- `backlog instructions task-creation` before creating or splitting tasks
- `backlog instructions task-execution` before planning, changing status or assignee, adding a plan or implementation notes, or implementing task work
- `backlog instructions task-finalization` before checking acceptance criteria, writing final summaries, or moving tasks to terminal statuses

Use `backlog <command> --help` before running unfamiliar commands. Help shows options, fields, and examples.

Do not edit Backlog task, draft, document, decision, or milestone markdown files directly. Use the `backlog` CLI so metadata, relationships, and history stay consistent. The only exception is in "Tasks" above: an agent without CLI access that John explicitly permits to add or change tickets.

</CRITICAL_INSTRUCTION>
<!-- BACKLOG.MD GUIDELINES END -->
