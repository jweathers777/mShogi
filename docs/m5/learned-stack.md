# Generic learned-evaluation stack

One sparse network, one self-play generator and one trainer for every game.
Chess, Standard Shogi and Chu Shogi use the stack. Other games add a feature map, a packed record and
a generator module. The campaign that uses the stack is in
[doc-2](../../backlog/docs/learning/doc-2%20-%20Learned-evaluation-campaign-proposal-after-MSH-55.6.md).

## Network

[`learned.rs`](../../crates/mshogi-search/src/learned.rs) is the native
inference. [`template.py`](../../tools/learning/template.py) is the PyTorch
model and the exact integer reference. Each component is a setting:

| Component | Values |
| --- | --- |
| Width | 1 to 1,024 lanes per perspective |
| Activation | Clipped ReLU, or squared clipped ReLU |
| Royal buckets | Weight sets selected by the own royal piece (for example the King's square) |
| Output buckets | Head selected by piece count: `(pieces − 1) × buckets / max_active` |
| Linear bypass | Per-feature, per-output-bucket value added to the score (mover minus opponent) |

Accumulators are `i16` lanes. The loader proves that no reachable sum can
overflow: for each lane, the absolute bias plus the `max_active` largest
absolute weights is at most 32,767. It also bounds the bypass and the head in
`i32`. The trainer clamps weights to the same bounds, so every export loads.
Integer scales: first layer 127, head 64, bypass 64. The output divisor is
127 × 64 for clipped ReLU and 127² × 64 for squared clipped ReLU. Rounding is
to nearest, ties away from zero. Scores are limited to ±20,000 cp.

Chess uses the classical evaluator on boards with five or fewer pieces. Standard Shogi uses the selected evaluator throughout the game.

### Model file, format 2

Little-endian. The model identity is the SHA-256 of the whole file.

| Field | Type |
| --- | --- |
| Magic `MSHNNUE` and a zero byte | 8 bytes |
| Version (2), inputs, width, activation (0 clipped, 1 squared), royal buckets, output buckets, bypass (0 or 1), `max_active` | 8 × u32 |
| Profile length, feature-map length | 2 × u16 |
| Rules profile, feature-map identity | UTF-8 |
| Rows: royal × inputs × width | i16 |
| Bias: width | i16 |
| Bypass: royal × inputs × output buckets (only with bypass) | i32 |
| Head: output buckets × (width mover lanes, width opponent lanes) | i16 |
| Head bias: output buckets | i32 |

The loader rejects a file for another rules profile or an unknown feature
map. The [synthetic fixture](../../tools/learning/fixture/synthetic.nnue) uses
every component. Its [known answers](../../tools/learning/fixture/synthetic-vectors.json)
are checked in Rust and Python.

### Chess feature maps

| Identity | Royal buckets |
| --- | --- |
| `mshogi.chess.piece-square-768.v1` | 1 |
| `mshogi.chess.king4-mirror-768.v1` | 4: own King on rank 1, 2, 3–4 or 5–8, files mirrored so the King is on a–d |

An input is `(6 × (piece colour ≠ perspective) + kind) × 64 + square`. Black
reverses the ranks. A King move that changes its own bucket or mirror
rebuilds that perspective after the move.

F1 is bundled as `b392c294…`, the exact format-2 re-encoding of its original
export `a2124a2b…`. [F1 known answers](../../tools/learning/fixture/f1-vectors.json)

### Standard Shogi feature map

`mshogi.shogi.board-hand-2344.v1` uses one royal bucket. Board squares follow
SFEN order. Gote rotates them 180 degrees. A board row is
`(14 × enemy + face) × 81 + relative_square`. The faces are King, Rook,
Bishop, Gold, Silver, Knight, Lance, Pawn, Dragon, Horse, promoted Silver,
promoted Knight, promoted Lance, and promoted Pawn. Rows 2268–2343 encode
positive hand counts by relative owner, kind in SFEN hand order, and count.
A side has 38 rows across the seven kinds. Empty hands have no active row.
The complete board and hands activate at most 40 rows per perspective.

For eight output buckets, the phase is the number of hand pieces on both
sides plus the number of promoted faces on the board, capped at seven.
Captures, drops, promotions, and their reversals update both perspectives
and the phase. The initial game selects bucket zero.
The native USI player accepts a model by its SHA-256. [USI options](../m4/usi.md)

### Chu Shogi feature map

`mshogi.chu.origin-protection-11808.v1` uses one royal bucket. A row is
`(41 × relative_owner + identity) × 144 + relative_square`. Square zero is
file 12 on rank 1. Gote rotates the board by 180 degrees. Identities 0–20
follow the 21 original kinds in the [Chu profile](../m4/chu/profile.md).
Identities 21–38 follow the same order for promoted originals, skipping King,
Lion and Free King. Identities 39 and 40 are a protected original Lion and a
protected promoted Kirin. Each occupied square supplies one row for each
perspective. The initial board has 92 pieces. With multiple output buckets,
the head uses board occupancy, including both King and Prince.

The search position installs a verified model at the root. When a complete
action succeeds, its reversal record identifies the old mover, both captured
pieces and the previous Lion rights. The evaluator updates the affected
squares after admission. Unmake applies the reverse updates.

## Self-play generator

`cargo run --release -p mshogi-search --example selfplay -- OPENINGS.jsonl OUT.shard --games FIRST..END --nodes N [--random-plies R] [--seed S] [--max-plies P] [--threads T] [--model FILE.nnue] [--histories FILE.jsonl]`

- Each line of the catalog has an optional `fen` and optional `moves`.
- Game `g` starts from line `g mod lines`. Then it plays 0 to R uniformly
  random legal moves. A fixed generator seeded by `S` and `g` selects them.
- Each move is a fixed-node search by the named model, or by the classical
  evaluator. One search table is kept for each game.
- A position is kept if it has more than five pieces, the side to move is not
  in check, the chosen move is quiet, and the score is finite and not a mate
  score. Its labels are the playing search's score and the game result.
- Positions of unfinished games are dropped.
- For a diagnostic replay, `--histories` writes one JSON line per concluded
  game with its game number and complete move list, including the opening.
  Compare the replayed packed records with the original shard before using a
  history for a deeper search.
- The output does not depend on the thread count. A dataset of N positions is
  the first N records of consecutive shards. Thus every smaller stage is a
  prefix of a larger stage.

A shard is the magic `MSHSHRD` and a zero byte, version 1 (u32), the header
length (u32), a JSON header, and the records. The header holds the settings,
the evaluator identity and the generator counts (searches, nodes, skips by
reason, results). New shards include `game_work`, the node and search totals for
each game in order. A node-matched dataset includes whole games up to the
budget. A fixed-position prefix charges the full last game because its result
supplies training labels. A Chess record (`mshogi.chess.packed-38.v1`) is 38 bytes:

| Field | Type |
| --- | --- |
| Occupancy, bit 0 = a1 | u64 |
| One 4-bit piece per occupied square in square order, `6 × colour + kind` | 16 bytes |
| Side to move (0 White) | u8 |
| Result for the side to move (0 loss, 1 draw, 2 win) | u8 |
| Search score for the side to move, cp | i16 |
| Ply after the catalog moves, random plies included | u16 |
| Catalog line, game number | 2 × u32 |

[`shards.py`](../../tools/learning/shards.py) reads shards, decodes Chess
inputs for any feature map, and reports yield, unique positions, duplicates,
games, catalog lines, the decided share and the piece-count distribution.
`overlap` gives the share of one dataset's positions that occur in another.

Standard Shogi generation takes `--game shogi` and eight-ply USI move
families from `selfplay --shogi-openings COUNT SEED`. The pilot reserves
development and training families before generation. Each eight-ply board
and hand combination occurs once. The Shogi worker also excludes every
reserved mover-relative input from the training records. The 109-byte record
stores 81 board codes in SFEN order (zero for empty, otherwise
`1 + 14 × owner + face`), 14 hand counts by owner and kind, then side,
result, score, ply, opening line, and game number in the Chess field widths.
The worker retains quiet drops as well as quiet board moves. Rules-owned
game conclusions supply the labels.

Chu generation takes `--game chu` and a JSON-lines catalog of canonical Chu
records in the `record` field. Generate standard-root, eight-ply histories
with `selfplay --chu-openings COUNT SEED`. The 160-byte packed record holds
144 byte-sized board codes, the mover and result as bytes, a signed
little-endian 32-bit search score, a 16-bit ply, and 32-bit opening and game
indexes. Empty squares are zero. Occupied squares store
`1 + 41 × owner + identity` with the identities above. The history sidecar
keeps the complete canonical record, nodes, completed depth and score for
each search, including unfinished games. To verify a shard, replay the
record and compare each retained row's mover-relative input, ply, score and
native outcome. The producer excludes depth-zero scores, captures on either
leg, promotion, all-royals threats and unfinished games.

## Trainer

`python -m tools.learning.fit CONFIG.json OUT_DIR [--resume]`

The configuration needs `shards` and `width`. Optional fields and defaults
are in [`fit.py`](../../tools/learning/fit.py): `positions` (dataset prefix),
feature map, activation, output buckets, bypass, batch size, epochs, Adam
learning rate with exponential decay to `final_learning_rate`,
`outcome_weight` (default 0.25), `score_scale` and `device`. The target is
`(1 − w) × sigmoid(score × k) + w × result`, with
`k = score_log_odds_per_cp`, with default `ln 10 × 0.95 / 400`. The prediction is `sigmoid(output × k × score_scale)`.
Games whose number hashes (SplitMix64) to zero modulo `validation_modulus`
(default 64) are held out. Training drops every position that also occurs in
a validation game, including the same mover-relative input with colors and
ranks reversed. Set `validation_unit` to `line` to keep repeated games from
one catalog family together. For a converted corpus with existing split
assignments, pass its validation shards as `validation_shards`; the trainer
checks that the two sets have distinct families and model inputs. Each epoch writes a checkpoint and a format-2 export. `fit.json`
records the history, the selected epoch (lowest validation loss), throughput
and dataset statistics. Loss describes; strength decides.

The [fixed-work Chess comparison](../../tools/learning/campaigns/msh556_stage4.py)
exports a declared optimizer update within its epoch and retains the end of
epoch 32. The decay horizon is fixed in optimizer steps. After that horizon
the final learning rate stays constant. A saved cursor, Adam state and
seed-derived epoch permutation reproduce the next minibatch on resume.
The one-epoch memory preflight supplies the first checkpoint of the same
trajectory. Each epoch and the matched update have a digest-bound checkpoint
in the campaign store. Use its step reference when resuming an interrupted job.
The curves record examples seen, including partial last batches, and evaluate
the exported models on one held-line panel shared by both corpus sizes.

`initialize_from` starts from an export with the same feature map and the
same or a smaller size. Extra lanes get zero head weights, buckets copy the
source, and a new bypass starts at zero. A source outside the new model's
weight limits is rejected. With the same activation, the start gives the
source's exact scores; a test checks this for F1 in a width-128,
eight-bucket, bypass model.

A positive `fixed_updates` selects the exact final optimizer update. Each
epoch begins with a seeded permutation of the training rows. Cycle that order
to fill its last minibatch, and stop at the specified update, including
mid-epoch. All compared fits then use the same batch size, examples seen and
step-based learning-rate horizon.

The [Chu pilot worker](../../tools/learning/campaigns/msh1352.py) uses the
native [Chu clocked runner](../../crates/mshogi-runner/examples/chu_learned_match.rs).
One process plays one game with distinct search tables for its two
participants. Each side charges its measured native search time to the
shared experiment Fischer-clock policy. Reports identify each verified model,
record depth and occupancy for every turn, and replay the opening, complete
actions, clock balances, stop and final outcome. The campaign runs these
processes on separate physical CPU slots.

## Google Cloud Batch

[`stack.py`](../../tools/learning/stack.py) runs three operations:

- `speed` measures fixed-work node rates on one thread. Chess measures
  classical, F1, A1, A2 and A2 with King buckets. Standard Shogi measures
  classical, A0, A1 and A2 on nine frozen roots. Chu measures the opening,
  middlegame, compound and sparse roots. Pass the same exported weights to
  each platform when comparing machines. A fresh lightweight process measures
  native peak RSS so the trainer's allocations do not affect it.
- `generate`: one shard for each task; set `dataset`, `openings` (`key` and
  `sha256` under the store), `first_game`, `games_per_task`, `nodes`,
  `random_plies`, `seed` and `model` (a bundled model ID, or null for
  classical). When extending a dataset, set `first_shard` and `first_game` to
  the next unused shard and game numbers;
- `fit`: one task; set `name`, `shards` (keys) and the trainer `config`. Optional `validation_shards` are keys of a fixed
  validation partition. The worker stores the final optimizer checkpoint, checks
  each epoch export against the selected game’s native evaluation and reports time through
  the selected epoch including shard download.

The generic Chess stack stores datasets and fits under
`gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/stack-v1/`
and task reports under `runs/MSH-306/jobs/`. Each campaign selects its own
learning and evidence prefixes.

One image, built from [`Dockerfile.stack`](../../tools/learning/Dockerfile.stack),
serves the stack and every campaign operation. It holds the self-play
generator, the speed probe, the trainer, the `mshogi` engine, the
`mshogi-match` runner, the strength helper and the native opening-identity
module. Build it from a committed revision:

```sh
CTX=$(mktemp -d)
git archive HEAD | tar -x -C "$CTX"
git rev-parse HEAD > "$CTX/REVISION"
cp tools/learning/Dockerfile.stack "$CTX/Dockerfile"
gcloud builds submit "$CTX" --project=mshogi --region=us-central1 \
  --machine-type=e2-highcpu-8 \
  --tag "us-central1-docker.pkg.dev/mshogi/mshogi-experiments/stack:$(git rev-parse --short=12 HEAD)"
```

Pin the image by digest in the settings. Submit with
`python -m tools.learning.stack submit --job NAME --settings S.json --cloud C.json`
from an environment that has the learning dependencies and
`tools/experiments/requirements-controller.txt` (the wait uses Pub/Sub).
Use `wait --job NAME` to reconnect after a local interruption. In the cloud
configuration, set `network` to `projects/mshogi/global/networks/mshogi-batch`
and `subnetwork` to
`projects/mshogi/regions/us-central1/subnetworks/mshogi-batch-us-central1`.
This subnet reaches the registry and the learning assets.

## Campaigns

A campaign is one constants module in
[`tools/learning/campaigns/`](../../tools/learning/campaigns/). It names its
store (a learning-asset folder), its evidence prefix under `runs/`, its
approval, the rules of its clocked blocks and the stored decisions that the
replay re-derives. A running campaign also defines `OPERATIONS` and ends with
`jobs.main(sys.modules[__name__])`. Then `python -m tools.learning.campaigns.NAME`
has the same `submit` and `wait` commands as the stack. The shared parts are
in [`tools/learning/campaign/`](../../tools/learning/campaign/):

| Module | Purpose |
| --- | --- |
| `objects` | Digest-bound JSON objects: `save` returns a key and SHA-256, `fetch` checks it |
| `jobs` | Settings under `STORE/jobs/NAME/`, Batch submission, the UID-filtered Pub/Sub terminal event, the worker that checks the campaign identity and writes `EVIDENCE/jobs/NAME/task-NNNNN.json` |
| `sequence` | Fixed approved stages, conservative budget reservations, result retrieval, continuation conditions, owned cleanup and durable handoff |
| `families` | Opening identities (`root`, `prefix`, linked `family`), seeded legal starts, the depth-4 balance screen, the exposure ledger and source-balanced reservation |
| `matches` | Paired color-swapped games with the native runner, one game per physical CPU, with replay and technical reviews |
| `estimate` | Pair strength, source-stratified score, paired differences and the ordered SPRT |
| `clock` | A clocked block against one opponent with same-source replacements and a stage rule |
| `screen` | The adaptive multi-candidate screen |
| `formal` | The ordered formal SPRT, its stop observer and the H1 promotion |
| `operations` | `clock`, `screen` and `formal` operations, each with its `-result` step |
| `replay` | Re-derive stored decisions |

### Unattended execution

Apply the [shared budget and supervision rules](experiments.md#planning-and-supervision).
Verify the registered thread belongs to the originating decision owner when
a worker launches the command.

In a Codex chat, `submit`, `wait` and `sequence` automatically register the
command with `~/.local/bin/codex-computation` before returning. A missing
installation stops launch. The child executes the whole command, then sends one
callback to the originating chat. End the turn after the launcher reports
`armed: true`. A coordinator waiting for this worker also ends its turn. The
shared source, global instructions, installation and client-upgrade smoke live
in the dotfiles repository under `codex-operator/`; the installed guide is
`~/.local/share/codex-operator/README.md`. Do not remove that capability when
retiring a campaign. Other local commands use the same launcher explicitly.

For a fixed list of already approved stages, use:

```sh
python -m tools.learning.campaigns.NAME sequence --plan runs/TASK/sequence.json
```

The JSON plan has `name` (a unique Batch-style ID), `task`, `branch`, `approval`
(the campaign module's approval), `cap_usd`, `spent_usd`, `active_usd` (other
committed work), and `stages`. Each stage supplies:

| Field | Value |
| --- | --- |
| `job` | A new, unique Batch job name |
| `settings` | The existing submit settings, including operation, tasks and pinned image |
| `cloud` | The existing cloud configuration, including reviewed `vm_hourly_usd` |
| `reserve_usd` | A conservative total stage allowance, including storage and other costs |
| `review_after` | Whether this stage ends at a model decision |
| `continue_if` | Optional list of `{ "key": "decision.json", "equals": { "outcome": "pass" } }` conditions in the campaign store |

Use the existing `-result` operations to perform scientific validation and
derive decisions. The sequence retrieves all task result objects and applies
the frozen continuation conditions. A failed condition ends at review; it does
not choose another candidate. The plan's stopping and selection rules must
already have approval. The controller does not infer a campaign from prose.

Before each dispatch it compares prior spending, active commitments and the
full next reservation with the cap. A reservation must cover at least all task
attempts at their cloud time limit plus ten minutes per attempt for startup and
cleanup. The full reservation stays charged after completion; elapsed runtime
does not silently release funds for more work. This is a conservative estimate,
not an exact bill or a hard provider billing limit. Batch enforces task time and
retry limits even if the Mac is offline. Provisioning delays, disk retention and
failed cleanup can exceed estimates; an unknown cleanup retains the active
reservation and stops further dispatch. No local script can guarantee a hard
GCP billing ceiling through a provider or host outage.

The controller stores its plan and progress under `STORE/sequences/NAME/`.
It records submission intent before the API call, reuses exact settings and
job identity on recovery, and never resubmits an uncertain request. Pub/Sub
duplicates are handled by the existing UID-filtered subscriber. Results remain
in the campaign evidence store. Cleanup uses the existing owned-job deletion
and verifies absence of jobs, VMs and disks. Each invocation writes one handoff
with the outcome, evidence references, cost reservations and next stage.

After interruption, first inspect the shared operator outcome and the sequence
handoff. Confirm the old local controller has stopped and reconcile any
uncertain Batch submission. A missing job after a submission intent is not
permission to submit it again. If a cloud controller claim remains, inspect
`STORE/sequences/NAME/controller.json` and use
`sequence --plan PLAN --reconciled-controller TOKEN` only after confirming that
owner has stopped. Launch the recovery command through `codex-computation` with
a **new** callback ID; normal launch deliberately rejects the old ID. Matching
completed stages are reused, unfinished submitted jobs are reattached, and
already verified cleanup is retained. A budget increase or changed plan needs
a newly approved sequence containing only the remaining stages and the prior
costs. Do not edit the old immutable plan or reuse its paid job names.

The Standard Shogi pilot uses the `msh1351` campaign, the shared adaptive
screen, and the native clocked USI runner. The campaign stores its banks,
dataset manifests, fits, settings and decisions under
`learning/shogi/mshogi.shogi.csa36.v1/sources/pilot-1351-v1/`. The clocked
runner replays every accepted action and the Fischer clock for each color.
Use `python -m tools.learning.campaign.replay msh1351` to reproduce the
adaptive decision. The campaign store holds its resource and asset ledger at
`reports/run-ledger.json` and the S2 gate calculation at `gates/s1.json`.

### Reserve openings

Annotate candidate rows (`id`, `source`, `moves`) with `families.annotate`,
then `families.link` them with every earlier row. `families.ledger(store, refs)`
collects exposed families, roots and prefixes from stored key lists, opening
rows, bank maps and decisions. For Chess, the stages campaign's
[`reserve`](../../tools/learning/campaigns/msh556_stages.py) combines
[`msh556_leaves.EXPOSURE`](../../tools/learning/campaigns/msh556_leaves.py)
with the earlier study, the historical classical input roles and the
annotated original and formal openings. The whole 3,200-family formal bank
stays reserved, including the 2,294 families with no formal game. In the
original stage catalog, six self-play lines crossed eight-ply formal prefix
identities before the self-play start. Four previously unplayed formal indices
have this exposure: 1082, 1154, 1693 and 2582. Unplayed index 958 matched a
line reserved only for confirmation. The matches were intermediate prefixes.
The durable `banks/repaired/formal-identity-audit.json` in the stages store
identifies the lines and prior formal indices. Before proposing future formal
use, give John this exposure record with the proposed plan.

When drawing fresh families after the stages campaign, also add the keys
from each bank in both durable stage catalogs, `reservation.json` and
`reservation-v2.json`. Read each object from `msh556_stages.STORE` and pass
its `banks.values()` to `families.ledger` on the same store. The second catalog
replaces exposed families at their original bank indices. The repair replays
each candidate move sequence and checks every prefix against the historical
opening roots and formal identifiers. New self-play training also filters
exact historical held-role inputs by structural identity. Both catalogs
include self-play,
both architecture screens, scale probes, confirmation, regression and
spares. `families.reserve` blocks a family if any member was exposed.
It draws each eligible family once in seeded order and alternates the
opening sources.

The [Chess scaling campaign](../../tools/learning/campaigns/msh556_stage3.py)
also reserves its 256 development families in `banks/stage3.json.gz` in the
stages store. Include this bank in future exposure checks. Its audit checks
every ply of every linked candidate line against historical training inputs,
current packed training prefixes, formal identities and prior reserved roots.
It also checks each candidate root and eight-ply prefix against intermediate
positions of earlier openings. The corresponding data audit verifies the
ordered packed bytes of the earlier eligible prefix before the larger fit.
Stage 4 also reserves all 192 families in `banks/stage4.json.gz`. Future
opening and training audits must include both scaling banks. Its fixed
comparison plays three predetermined exports against F1 on the same families
in three blocks. Replay the final result to reproduce the primary and both
attribution contrasts from those stored blocks.

The independent Chess confirmation uses `msh556_confirmation`. Its audit
checks each proposed opening and its linked siblings against the historical
training and held inputs, opening roots, eight-ply prefixes and played opening
paths. Only an exact alias of the slot under review is exempt from its own
reservation. The audit keeps qualifying slots and fills objective failures in
the original source and seeded order. Both halves of the 384-pair match use
one audited bank and series. The shared clock reducer applies the 51.5%
threshold after all slots have a scored pair. Include the confirmed bank and
any technical replacements in subsequent exposure checks.

The independent classical regression uses `msh556_qualification`. It audits
the regression slots and spares against the completed confirmation and prior
roles. A player with `frozen_binary` loads the executable of that SHA-256 from
the worker image. The runner records and verifies both executable identities
for every game. The regression reducer uses the equal-source score and its
95% upper limit after all 384 pairs.

The formal reserve audit in `msh556_formal_bank` traces a reserved opening
back to its original catalogue and stored family. When a historical aggregate
also contains a self-reservation, the audit restores independent observations
from the underlying datasets and game histories. The audit reconstructs the
original source pools to include alternate openings linked to each family.
It checks each opening path against protected roots, and each opening root
against protected paths. The first observed board of an old match is its
registered starting board. Two openings can share earlier forced plies.
The same packed-corpus pass checks the recovered
confirmation sibling boards. The resulting bank records the original index
of each selected family. The formal runner requires a clean confirmation
supplement and the owner-approved copy of the exact proposal, including its bank, settings,
worker digest and runtime identities.

### Play and decide

A match series names its opening `bank`, its `players` (a model digest, with
an optional store `key`, or null for classical), `candidates`, `opponent`,
index range, `clock` (for example `60+0.6`) or `nodes`, `slots` and `tasks`.
Each candidate's configuration identity binds every pair. A flagged or faulty
game counts only after a `technical-review.json` beside it: `unscored`, or
`genuine-clock-loss` for a clean verified clock conclusion. A failed attempt
can be retried only when the review shows that no game began.

- **Clocked block** (`clock`, then `clock-result`): development,
  confirmation and regression. The stage rule maps the source-stratified
  score and standard error to an action. Unscored pairs take the next spare
  family of the same source in a separate series (`replacements: true`),
  skipping spares that this block or an earlier block used. A continued block
  (`previous`) must keep the candidate, opponent, players, bank and clock.
- **Adaptive screen** (`screen` and `screen-result` for each `round`): all
  candidates play one opponent on one shared bank in blocks of 64 pairs.
  After each round the leader has the highest mean over the pairs that every
  active candidate scored. A candidate whose paired difference from the
  leader is below zero by more than two standard errors is dropped. The
  screen stops with one candidate or at the per-candidate maximum (default
  384 pairs). When `pair_budget` is set, the screen also stops if the next
  complete block for the survivors would exceed the stage total.
  `screen/SERIES/round-N.json`
  keeps the active and dropped candidates, the paired differences and each
  candidate's stratified and per-source scores.
- **Formal test** (`formal`, then `formal-result`): one candidate on the
  reserved families from index 0. `plan` references the plan object that John
  approved; every formal operation checks the series, both players and
  models, bank, maximum, SPRT, clock, slots and image against it. Each slot reads the ordered prefix before
  it starts a pair. The first boundary or the maximum writes `stop.json`.
  The result recomputes the stop, records overshoot pairs apart, and on H1
  calls the campaign's `promote` to publish the qualified generation (an H1
  without `promote` is an error).

### Replay stored decisions

```sh
uv run --project tools/learning --no-sync python -m tools.learning.campaign.replay \
  msh555 msh556 msh556_leaves msh556_stages msh556_stage3 msh556_stage4 msh556_confirmation msh556_qualification msh556_formal_bank
```

The replay reads durable stored objects only. It re-derives the MSH-55.5
development rankings and the formal result that qualified F1 (from its
pentanomial counts), the clocked blocks and formal results of the first
two MSH-55.6 campaigns, and the score-scale probes and adaptive screen
rounds of the stages campaign. It also reproduces the three Stage 4
contrasts from the same 192 families in the three fixed blocks, the 64M
confirmation against F1, its regression against the frozen classical engine, and the formal test that qualified the 64M export. The clock
and screen decisions retain the individual pair rows. A difference between the stored and recalculated
decision fails the replay. Offline move panels and training losses remain diagnostics.
