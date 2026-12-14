---
id: doc-5
title: Cloud experiment monitoring and Codex continuation
type: other
created_date: '2026-12-14T12:08:00Z'
updated_date: '2026-12-14T12:08:00Z'
---
## Finding

Investigated on 14 December 2026 using read-only evidence from the two Codex Desktop chats, their workers, the repository at ed4f0d6, and the formal Chess controller scripts. The recorded desktop runtime and the installed CLI both identify version 0.174.0-alpha.17. The Batch subscriber and the filesystem watcher can wait without any model inference. The cost arose when the Codex agent loop returned from bounded waits and asked the model what to do next.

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

The formal Chess scratch controller called `jobs.submit` and wrote a local completion file. Its `watch.py` blocked in macOS `kqueue.control(None, 1, None)` and started `result.py` on completion. The result code retrieved and validated evidence, replayed the decision and recorded it. A separate script checked cleanup. Neither the subscriber nor the filesystem watcher contained a Codex call. The wait loop in the coordinator observed its subagent, a separate layer. The comment about a computation exit notifier in `wait_for_completion` supplies no implementation or destination. The local watcher depends on the Mac and scratch files. A controller crash before writing the file leaves the watcher without that signal.

## Supported continuation

The matching Codex source sends child terminal results with `trigger_turn = false`. An explicit follow-up, outstanding durable sleep, or eligible agent message wake has different semantics. The installed CLI reports `wake_on_agent_messages` as under development and disabled. A durable Codex sleep can wake for internal mail or a timer. Google Pub/Sub has no route into that sleep tool here. The traces establish the actual idle-parent behavior even though the desktop service's internal residency and per-thread feature overrides are unavailable. [Terminal result delivery](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/core/src/agent/control/completion.rs#L103-L119) · [Idle turn admission](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/core/src/session/turn_input.rs#L903-L923)

No native inbound Google Pub/Sub trigger for this local desktop chat was found. ChatGPT documents a limited set of connected-app event triggers on web and mobile. Desktop scheduled prompts use a timer. A final reply closes the ordinary agent loop. Longer bounded waits can reduce the frequency of inference while a turn is active but cannot guarantee delivery after the turn ends or the host restarts. [Scheduled and event-triggered tasks](https://learn.chatgpt.com/docs/automations?surface=app)

A trusted program can explicitly request one model turn when a decision is ready. The installed CLI advertises `codex exec resume <SESSION_ID> <PROMPT>`. An app-server client can use `thread/resume` and then `turn/start` with that thread ID. The SDK also exposes thread resumption and a run operation. Reading a thread or reconnecting to Batch is separate from requesting model generation. The desktop tool for sending an authorized follow-up takes an agent-initiated call. No live chat was resumed as a test. Validate host, identity, workspace, permissions, idle-state handling and desktop visibility with a disposable session before depending on same-chat delivery. [CLI resumption](https://learn.chatgpt.com/docs/non-interactive-mode) · [App-server protocol](https://learn.chatgpt.com/docs/app-server) · [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk)

## Proposed operation

1. Run the existing controller under a process supervisor independent of the model tool session. Use the existing workstation service if delay while the Mac is asleep is acceptable. For unattended deadlines or chaining during outages, put the necessary deterministic work on the existing Batch workers or a costed event-driven cloud service. Keep cloud-side limits sufficient to protect the authorized budget even if the controller host is offline.
2. Persist the approved plan, stage, job UID, result and asset references, exact resume position and spend in the campaign's existing durable records. On restart, reconcile the recorded job and evidence before submitting. Account for spent funds, the conservative cost of active jobs and the next unit. Stop safely before the cap, preserve evidence and verify resource cleanup even after failures. A terminal job state alone is insufficient proof of cleanup.
3. Derive routine results, validation and stage transitions in software. Advance preapproved stages in the specified order. Keep the existing statistical stops and selection rules. Escalate a decision boundary, unexpected failure, budget shortfall or final analysis. Leave an actionable handoff with the task, branch, evidence and next authorized action.
4. The lowest-complexity delivery is one notification backed by the checkpoint and an explicit manual resume. For automatic analysis, have one authorized dispatcher submit a fixed prompt and checkpoint reference to the designated idle owner. A duplicate event or a restart must not duplicate a paid job or known delivered analysis. If delivery is ambiguous or the owner is busy or unreachable, preserve the pending handoff and reconcile before retrying. An authorized new analysis session can read the same checkpoint when the original chat is unavailable. Both coordinators can end their turns during the run.

Test with a local fake Batch stream and a disposable Codex session. A deliberately quiet interval must produce zero model requests from the experiment and coordination path. A routine approved transition must also produce zero. A designated decision should produce one analysis request, including tests for event redelivery, restart and unavailable destinations. No active experiment, subscription or chat setting was changed for this investigation.
