---
id: doc-5
title: Cloud experiment monitoring and Codex continuation
type: other
created_date: '2026-12-14T12:08:00Z'
updated_date: '2026-12-14T13:58:00Z'
---
## Finding

Implementation update: John subsequently approved MSH-309 and MSH-310. Both are now implemented and verified; see the outcome at the end. The investigation below records the state before restoration.

Investigated on 14 December 2026 using read-only evidence from the two Codex Desktop chats, their workers, the repository at ed4f0d6, and the formal Chess controller scripts. The recorded desktop runtime and the installed CLI both identify version 0.174.0-alpha.17. The Batch subscriber and the filesystem watcher can wait without any model inference. The cost arose when the Codex agent loop returned from bounded waits and asked the model what to do next. The historical investigation recovered the project's one-shot `codex queue` callback. This is the first choice for restoration.

## Where the original solution went

John first proved the chat wake in a separate mShogi chat on 11 November 2026. A 20-second dummy computation finished, but its first attempt to queue a message failed because the sandbox could not open Codex's local database. A second attempt used normal authorized local access. The chat ended its turn at 08:16:19 Paris time. The recorded next turn started at 08:16:42 with the process-generated prompt. The model then confirmed the result. Archived chat `01a1c965-a998-7e60-a294-c3f8a4344ab1`, lines 141–164, establishes actual delivery and inference. It ran Codex Desktop 0.164.0-alpha.11.1.

| Date | What the record establishes |
| --- | --- |
| 11 November | In study chat `01a1c734-6d54-75e1-80e5-58074ecdc4dd`, line 841, John directed MSH-161 to remove the timer and queue the owning chat when the computation exited. Original commit `d84af1a6` added the instruction, a 109-line Python wrapper, four fake-CLI tests and an independent review. The rewritten commit `9ee5fbf` retains the instruction and task notes. |
| 11–13 November | MSH-162 connected a terminal Pub/Sub event to verified result retrieval and the exit wrapper. MSH-161 used it repeatedly. Its archived main chat contains 36 incoming prompts beginning with `Computation wrapper exited:`, 34 reporting success and two failure. These are delivered messages. The separate dummy test demonstrates the idle-to-active transition. |
| 13 November | After MSH-161 closed, commit `84b4c64` replaced the completed Chess directives in `AGENTS.md`. The timer prohibition and exit-wrapper instruction were in that block. The subsequent 20 November tool-neutral rewrite did not reintroduce them. |
| 20 November | MSH-211 deliberately removed historical evidence directories from all rewritten commits. The wrapper and its tests lived under `docs/m5/evidence/msh161/`, so they went with the evidence. MSH-212 retired the finished study runner and kept the shared GCP functions. |
| 2–10 December | MSH-300 fixed concurrent Batch waiters. Commit `79a4570` added the missing notification topic and terminal wait to Chess iteration jobs after John requested wakeups again. The consolidated campaign code kept the subscriber and job completion record. Its normal entry point does not attach a Codex owner or queue the chat. The December Chess and Chu records above show the consequence. |

[Original instruction in surviving history](https://github.com/jweathers777/mShogi/commit/9ee5fbf) · [Retirement of the task-specific instruction](https://github.com/jweathers777/mShogi/commit/84b4c64) · [MSH-161 study notes](<../../tasks/msh-161 - Competitive-Gameplay-Diagnosis.md>) · [MSH-162 live Batch pilot](<../../tasks/msh-162 - Parallel-Experiment-Runner.md>) · [MSH-211 backup and cleanup](<../../tasks/msh-211 - Git-History-Cleanup.md>) · [MSH-212 study-tool removal](<../../tasks/msh-212 - Finished-Study-Tools-Removal.md>) · [December Chess change](https://github.com/jweathers777/mShogi/commit/79a4570)

### Recover the original files

The verified GCS backup contains the original Git commit `d84af1a64ad076dc415bc7f938cf72fe8e0b8a94`. To inspect it independently, use an empty temporary directory and run the following commands there. The last command exercises a fake Codex executable and temporary child processes. [Backup object](https://console.cloud.google.com/storage/browser/_details/mshogi-experiments-216675633801/backups/mshogi-pre-rewrite-2026-11-20.bundle)

```sh
gcloud storage cp gs://mshogi-experiments-216675633801/backups/mshogi-pre-rewrite-2026-11-20.bundle history.bundle
git clone --bare history.bundle history.git
git --git-dir=history.git show d84af1a6:docs/m5/evidence/msh161/notify_exit.py > notify_exit.py
git --git-dir=history.git show d84af1a6:docs/m5/evidence/msh161/test_notify_exit.py > test_notify_exit.py
python3 -B -m unittest -v test_notify_exit
```

I extracted both files, matched their SHA-256 digests to the original independent review and reran all four tests on this Mac. They passed. The wrapper waits for its own child, records success or failure, then calls the installed CLI once with an explicit chat UUID and state reference. It records computation outcome and queue acceptance separately. Reusing the same receipt rejects a duplicate launch. A host crash or ambiguous queue result needs reconciliation. Its process-group cleanup is local and cannot verify cloud VM deletion. The archived `cloud-primary/wait_retrieve_batch.py` at commit `0bffc165` also shows how MSH-161 chained a single event wait to result retrieval and validation.

### Search outside mShogi

I searched ordinary and compressed Codex session records in both the current and archived session directories, local executable directories, shell configuration, LaunchAgents, Codex settings and skills, dotfiles, and other project trees under Development and Documents. The three matching Wayweave session records contained the mShogi instruction in tool output. Relevant other repository histories, including Wayweave, dotfiles and Symphony, did not yield another copy of the wrapper. Symphony independently has durable CI waiting and restart tests for its issue pipeline. Its checkpoint tests are a precedent for MSH-309. This search establishes the mShogi origin and covers the local sources inspected. It cannot rule out a copy in an offline backup or an unsearched account.

Neither global Codex instruction file was present on this Mac. The configured global `notify` program signals the Computer Use client when a Codex turn ends. It does not feed a completed shell command into the owning chat. No live job, schedule, chat or configuration was changed.

## What uses the model

| Event | Effect on Codex |
| --- | --- |
| A shell blocks, a deterministic script sleeps or polls, a Pub/Sub stream waits or renews its lease, or a watcher gets a file event | The process uses its own resources. None of these operations calls a model by itself. |
| A tool returns a timeout, a still-running session ID, a completed command, or an error to an active agent loop | Generating the result is deterministic. If Codex samples the next response to inspect it, call another tool, or report, that inference uses model capacity. Multiple tool/model exchanges can belong to one chat turn. |
| A timer or tool result is consumed inside one still-running program | Only exposing the result to the model loop can prompt inference. Internal retries can incur service or host costs. |
| A timestamp, UI notification, stored child result, or GCS object is recorded | Recording or displaying it alone starts no inference. A user prompt or an explicit turn-start operation can then invoke the model. |
| A recurring Codex automation fires with a saved prompt | A run that asks the model to check progress uses inference even when the answer is unchanged. The traces below show explicit waits. |

OpenAI describes the distinction between an inference, a tool execution and a complete chat turn in [Unrolling the Codex agent loop](https://openai.com/index/unrolling-the-codex-agent-loop/).

## Incident evidence

**Implement MSH-55.6 stages.** In its first seven completed turns, the coordinator issued 422 `wait_agent` calls. Of these, 259 returned `timed_out: true`. The ongoing eighth turn is excluded. On 13 December at 01:10:35 Paris time, a 15-minute wait expired. Two seconds later the model issued another wait. The associated usage record contains 180,566 input tokens, including 180,224 cached, and 21 output tokens. The next timeout came 15 minutes later. Counting both the usage record and its later display update would double-count the same inference. These are usage records for this chat. They do not give a conversion to subscriptions, dollars or percentage of quota. The remaining waits include genuine messages and useful work.

**Design Chu Shogi evaluation pilot.** Paris times span 13–14 December. The coordinator sent its last in-progress final reply at 15:22 on 13 December. Its worker continued in one turn, integrated MSH-135.2 at commit 3a361e2, and finished at 00:17 on 14 December. At that instant the parent recorded a completed subagent activity item. Its next turn began at 12:45 with John's status question, about 12 hours 28 minutes later. The worker itself issued 231 explicit Code Mode waits, 230 of which returned a still-running cell. Those calls include work other than Batch. The missed action was the parent’s completion report. [Chu task and results](<../../tasks/msh-135.2 - Chu-Shogi-Learned-Evaluation-Pilot.md>)

To reproduce the counts locally, use the JSONL session records for coordinator IDs `01a261ad-ee9d-7400-9447-ee0154d46884` and `01a26f43-c565-7620-b9e3-ef1cb5bf1783` and worker ID `01a26f50-ed68-7072-8d83-37e69c68144a`. Group by `event_msg.task_started`, count `response_item.function_call` by name, and join its output by `call_id`. The Chess example is at lines 2653–2656. The Chu parent completion item and next user input are at lines 603–612. The child's completion is at line 6406.

## Controller and watcher

The [Batch controller](../../../tools/experiments/gcp.py) checks status on attachment, subscribes by job UID, and checks again to close the subscription creation race. A matching terminal event causes an authoritative Batch lookup. The controller blocks on a future between events. The [campaign job wrapper](../../../tools/learning/campaign/jobs.py) stores settings, the job identity and completion in GCS. Its documented `wait --job NAME` reconnects to an existing job. MSH-300 already fixed concurrent controllers consuming each other's notifications. All 18 offline NotificationTests passed during this investigation. [Campaign commands and shared operations](../../../docs/m5/learned-stack.md) · [MSH-300](<../../tasks/msh-300 - Batch-Completion-Wait-Drops-Other-Jobs-Events.md>)

The formal Chess scratch controller called `jobs.submit` and wrote a local completion file. Its `watch.py` blocked in macOS `kqueue.control(None, 1, None)` and started `result.py` on completion. The result code retrieved and validated evidence, replayed the decision and recorded it. A separate script checked cleanup. Neither the subscriber nor the filesystem watcher contained a Codex call. The wait loop in the coordinator observed its subagent, a separate layer. The comment in `wait_for_completion` refers to the caller's historical exit wrapper. The learning launcher kept the wait and omitted the wrapper. The local watcher depends on the Mac and scratch files. A controller crash before writing the file leaves the watcher without that signal.

## Supported continuation

The matching Codex source sends child terminal results with `trigger_turn = false`. An explicit follow-up, outstanding durable sleep, or eligible agent message wake has different semantics. The installed CLI reports `wake_on_agent_messages` as under development and disabled. A durable Codex sleep can wake for internal mail or a timer. Google Pub/Sub has no route into that sleep tool here. The traces establish the actual idle-parent behavior even though the desktop service's internal residency and per-thread feature overrides are unavailable. [Terminal result delivery](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/core/src/agent/control/completion.rs#L103-L119) · [Idle turn admission](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/core/src/session/turn_input.rs#L903-L923)

No native inbound Google Pub/Sub trigger for this local desktop chat was found. ChatGPT documents a limited set of connected-app event triggers on web and mobile. Desktop scheduled prompts use a timer. A final reply closes the ordinary agent loop. Longer bounded waits can reduce the frequency of inference while a turn is active but cannot guarantee delivery after the turn ends or the host restarts. [Scheduled and event-triggered tasks](https://learn.chatgpt.com/docs/automations?surface=app)

The installed CLI 0.174.0-alpha.17 still accepts `codex queue --thread <UUID> --message "<handoff>"`. The message uses the owner's model. Use the documented `--resume` option when the target may need loading on the intended running local daemon or selected server. Queueing can succeed while the resume attempt warns and fails. Exit status zero proves acceptance only. A durable checkpoint permits manual continuation if the host or target is unavailable. The investigation did not send a new prompt to a live chat. Verify current desktop delivery in a disposable session before rollout. `codex exec resume` or an app-server client remain alternatives if the supported queue route cannot meet the requirement. [CLI queue reference](https://learn.chatgpt.com/docs/cli/reference#codex-queue) · [Matching CLI implementation](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/cli/src/queue_cmd.rs) · [App-server protocol](https://learn.chatgpt.com/docs/app-server)

## Recommendation and proposed instructions

**MSH-310 can go first.** Recover the two files from the backup and adapt the small exit-to-queue helper for the current CLI. Put one maintained copy and its tests in John's shared operator tooling, for example the dotfiles repository. Link the helper from global Codex instructions. The project-specific caller supplies the authorized destination, stage and checkpoint. If delivery is uncertain, reconcile the existing message before any retry. The November probe demonstrates why the launcher must have normal authorized local access. No new daemon or change in security settings is needed for the original loaded-chat path. [Global instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md)

**MSH-309 stays in mShogi.** Keep the existing subscriber, durable job settings, result reducers and cleanup functions. Connect them through the smallest campaign entry point needed to read the approved next stage, validate results, checkpoint spend and verify cleanup. Reconcile an existing job before resubmission. Protect the cap during a host outage and stop safely if spent funds plus active commitments plus the next unit exceed it. Keep authorization, statistical stopping and selection rules in the project. Wrap the approved sequence once, at the point where a decision or final analysis is due. Neither a fresh Pub/Sub transport nor a general-purpose scheduler is required by these findings.

**Proposed global instruction for coordinators and workers, subject to John's approval**

> Before launching unattended work, record its owner, checkpoint and next decision. Start the deterministic command with one completion callback to the authorized owner. Once the callback is armed and other useful work is finished, end the turn. Keep timers, process checks and routine progress inside software. Resume the model for a decision, an unexpected failure or final analysis. On restart, read the checkpoint and reconcile pending work and delivery before retrying. If automatic delivery is unavailable, leave an explicit manual resume action.

**Proposed mShogi instruction, subject to John's approval**

> Let the campaign controller advance all approved stages that fit the budget and stopping rules. Record the job UID, evidence, spend, cleanup state and next authorized action. Notify one owner at a review boundary. Both coordinator and worker must release their turns while only cloud work remains.

## Regression tests to add

| Test | Observable result |
| --- | --- |
| Run the four recovered fake-CLI cases in the shared helper's test suite | Success and failure queue once to the specified owner. Queue failure remains visible. An interrupted child records cleanup or the need for review. A duplicate launch does not queue again. |
| Launch a simulated multi-stage campaign through the normal coordinator/worker handoff. Advance a fake clock through several previous wait intervals, complete a routine stage, then complete a review stage. | During the quiet interval and routine transition, there are zero model requests and zero queued prompts from both layers. The review produces one addressed prompt with the checkpoint. Count calls at the model and queue boundaries, separately from internal process or status checks. |
| Replay a terminal event, interrupt around submission or delivery, and simulate CLI acceptance with a failed resume warning | No duplicate paid work or blind duplicate prompts. The handoff distinguishes pending delivery from observed consumption. Reconnect or manual recovery finds the original evidence. |
| After a CLI or desktop upgrade, run an opt-in smoke test in a disposable idle chat | The initial turn ends. A dummy computation queues one prompt. The target records one new turn and an acknowledgment. Keep this out of timed automation and routine CI. |

At the end of the investigation, the historical tests and 18 Pub/Sub notification tests passed. The additional tests and instruction installation were then proposed work.


## Implementation outcome

John authorized restoration, shared installation and global/project instruction changes on 14 December. The maintained source is now [dotfiles/codex-operator](https://github.com/jweathers777/dotfiles/tree/neovim/codex-operator), commit 86d41d6. A macOS user service supervises durable commands independently of a model turn. Its permanent installed copy and global instructions survive worktree removal. Local work uses `codex-computation`; mShogi campaign submit, wait and sequence commands attach it automatically. Fixed approved stages reuse the existing subscriber, validators and owned resource cleanup. [Campaign launch and recovery guide](../../../docs/m5/learned-stack.md#unattended-execution).

The 19 shared operator tests pass, including the four recovered tests. Operator [Linux/macOS CI](https://github.com/jweathers777/dotfiles/actions/runs/49299824685) and mShogi [Linux/macOS/Windows CI](https://github.com/jweathers777/mShogi/actions/runs/49302029758) passed. There are 56 focused campaign, Pub/Sub and cleanup checks. Two fresh projectless chats discovered the global mechanism, ended their initial turns, then each consumed and acknowledged exactly one callback. The permanent-installation chat is `01a274c7-9b6e-7e02-9245-8e8b3b5300e1`; its launch and callback turns are recorded in MSH-310. The implementation chat also resumed from its two real CI waits, without intervening model polling. Evidence is under `gs://mshogi-experiments-216675633801/runs/MSH-310/completion-callbacks/`.

The default is one addressed delivery attempt. The CLI has no queue idempotency key, so ambiguous delivery is retained with one non-model notification and an explicit reconciliation path, never a blind retry. Actual acknowledgement is distinct from queue acceptance. A deleted or unavailable chat cannot be guaranteed to resume. The Mac must be awake and logged in for local execution and delivery. Cloud task/retry limits continue remotely, but provisioning and failed cleanup mean conservative cost reservations are not an absolute provider billing cap. These limits and the repeatable client-upgrade smoke are documented in the shared guide. No active experiment was started, stopped or changed by this work.
