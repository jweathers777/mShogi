# Chess model training and export

Use the verified datasets from [Training datasets](training-data.md). The
[learned-evaluation program](learned-evaluation.md#first-chess-evaluator)
defines the reference features, targets and arithmetic. The trainer fits one
shared sparse transformer and a mover-first linear head. Its width is a
setting. The 64-lane synthetic fixture gives native inference a fixed parity
case. Campaign architecture, data volume and compute come from measured
comparisons.

## Run the fixture

Use Python 3.13 and the locked CPU environment. Run these commands from the
repository root. Use the same `WORK` across fit and resume. The fixture uses
21 training rows, 30 validation rows and 22 test rows.

```sh
python -m pip install uv==0.12.18
uv sync --project tools/learning --locked
WORK=$(mktemp -d)
DATASET=$(cat tools/learning/fixture/dataset-id)
uv run --project tools/learning --no-sync python -m tools.learning.cli fetch \
  --root "$WORK/datasets" "$DATASET"
uv run --project tools/learning --no-sync python -m tools.learning.train fit \
  --root "$WORK" --settings tools/learning/fixture/training.json --stop-at-step 2
uv run --project tools/learning --no-sync python -m tools.learning.train fit \
  --root "$WORK" --settings tools/learning/fixture/training.json --resume
```

The settings require a root `dataset` ID, `seed`, `width` (1 to 1,024),
`batch_size`, `epochs` and `threads`. The trainer reads the root's verified
ancestry once, oldest first, and preserves the split of every row. The
optional `learning_rate` defaults to 0.001 (Adam). `outcome_weight` defaults to
0.25, with the remaining weight on the teacher probability. `patience` counts
validation passes without improvement. Zero disables early stopping.
`checkpoint_batches` sets an additional checkpoint interval. Zero saves at
validation boundaries and explicit pauses. For labels from a learned engine,
identify the producing `parent_generation` and `parent_model`. For a
classical parent, give the producing baseline generation ID and a null
`parent_model`. Fixture fits can omit both. A learned generation record
requires a verified parent.

A training ID hashes the canonical settings, dataset lineage, trainer source
hashes, dependency lock and CPU/Python/PyTorch runtime. Keep the same pinned
image and machine type when resuming in Batch. The checkpoint saves the model,
Adam state, PyTorch random state, epoch, data cursor and validation history.
The seed and epoch reconstruct the sample order. Publication at an interval,
at the end of each epoch, and at `--stop-at-step` gives a complete checkpoint.
The trainer resumes from the latest published manifest. After an interruption
between checkpoints it repeats the subsequent batches in the same order.
Bitwise repeatability is checked within one runtime. PyTorch describes the
limits across builds and machine types. [PyTorch reproducibility](https://docs.pytorch.org/docs/2.9/notes/randomness.html)

The lowest validation loss selects the checkpoint, with the earlier step
winning a tie. After the final checkpoint records the selection, the trainer
loads the selected weights, exports them and reads the test split to measure
float loss. The CLI result gives the validation history, selected checkpoint,
test loss, model SHA-256 and export ID. Model qualification uses playing
strength as specified in the learning program.

## Compare candidates on one assessment split

For an architecture or corpus comparison, set `defer_test` to `true`.
The trainer selects on validation, publishes the selected linear export and
leaves test metrics out of the result. For nested corpora, `validation_dataset`
can identify an ancestor or descendant with the same producing generation.
Use the same assessment dataset for every contender. It supplies validation
rows only during fitting. The research worker compares quantized predictions
on those same rows and averages paired differences within opening families.

Use `topology: "linear"` for the native format below. The experimental
`"residual8"` head adds eight clipped hidden units across both perspectives
and a direct linear skip. Its trainer checkpoints and quantized predictions
can be compared before implementing a playing engine for an admitted model.

Set `initialize_from` to an object containing a compatible `training_id` and
`step` to start a new fit from those weights. The new run has its own dataset,
optimizer, random state, epoch and validation history. `--resume` continues an
interrupted fit at its saved batch and restores its optimizer and random state.
The bootstrap selects a single model on independent equal-clock development
games before reporting its test-set error.

## Continue training from an observed checkpoint

For a fixed-corpus study, restore the model, Adam moments, RNG and absolute epoch
together. The original shuffle uses the training seed plus that epoch. Changing
only the epoch cap in a normal fit changes its training ID. A weights-only
`initialize_from` fit also restarts Adam and the shuffle cursor. The Chess
bootstrap `continue-fit` worker instead creates a linked training identity,
keeps per-epoch checkpoints, and records the learning rate, family-level
validation trend and source checkpoint. A repeated bounded request returns the
checkpoint at its own bound. Interruption inside an epoch resumes from the last
complete epoch and repeats the same permutation.

Monitor the same validation families for both schedules. Select checkpoints
before loading the separate calibration and comparison families. The
`shortlist` worker fits a positive scale directly to each native integer head,
including integer coefficient rounding and output clipping. It measures the
exported centipawn, probability and game-outcome errors separately. A common
fixed-work move panel can detect when search responds differently to the scale.
The `cv-lock` and `cv-screen` operations use development results. Formal
qualification has its own opening families and approval.

## Measure a candidate

The bootstrap match worker replays each game through the native runner. Its
series settings identify both executables, the exported model, opening catalog,
clock or node limits, colors and CPU density. Cached evidence must match the
request. The fixed-node diagnostic and equal-clock development comparison
can use the same reserved development families under distinct series names.
Formal qualification uses a separate opening partition.

Run density measurements on reserved performance families. Identify each
repeat by its attempt number. For each completed attempt, give the density
decision worker the Batch job name, attempt number and allocation duration
in seconds. The comparison reports admitted pairs per VM-hour with matched
startup and teardown overhead, alongside fixed-work NPS, depth and flags.
For a child fit from the selected development model, run `child-performance`
with its `extension_series`. The worker verifies the new export, checks
blunders and tactics, and measures both engines at the selected occupancy.
It preserves the original density decision for all equal-clock matches.

Inspect an interrupted or failed game against its retained evidence before
resuming the series. A `technical-review.json` beside a failed attempt
identifies `failure_sha256`, the technical `reason` and the `disposition`.
An `unscored` disposition preserves the failed attempt and advances the ordered
opening sequence. `retry-before-play` requires recorded evidence that the game
never started. For a replayed flag or protocol issue, the review beside the game
result identifies its `report_sha256`. An accepted `genuine-clock-loss`
requires a scored, verified clock conclusion and a clean protocol record.
A missing or mismatched disposition leaves that observation pending.

## Model file for Rust

The model is a little-endian binary identified by the SHA-256 of all bytes.
Read the following fields in order. Format 1 has a 44-byte fixed header.

| Field | Type | Value |
| --- | --- | --- |
| Magic | 8 bytes | `MSHNNUE` followed by a zero byte |
| Format version | u32 | 1 |
| Input count | u32 | 768 |
| Transformer width | u32 | 1 through 1,024 |
| First-layer scale | u32 | 127 |
| Head scale | u32 | 64 |
| Head bias scale and output divisor | u32 | 8,128 |
| Absolute score limit | u32 | 20,000 cp |
| Payload bytes | u32 | `2 * (768 + 3) * width + 4` |
| Rules-profile byte length | u16 | Length of `mshogi.chess.match.v1` |
| Encoding byte length | u16 | Length of `mshogi.chess.piece-square-768.v1` |
| Rules profile, then feature encoding | UTF-8 bytes | Exact strings from above, with no terminators |
| Transformer weights | i16 array | Feature-index order, width lanes per feature |
| Transformer bias | i16 array | Width lanes |
| Head weights | i16 array | Width mover lanes, then width opponent lanes |
| Head bias | i32 | One value |

Sum each perspective's rows and bias in 32 bits and clip lanes to [0,127] at
readout. Use a 64-bit head dot product and add the bias before dividing by
8,128. Export and readout round to nearest with ties away from zero. Clamp
the final score to ±20,000 cp. Import requires the expected whole-file digest,
header values and exact payload length.

The committed [synthetic model](../../tools/learning/fixture/synthetic.nnue)
and [known answers](../../tools/learning/fixture/synthetic-vectors.json) cover
both mover orders, signed half ties, and activation and output clipping. Each
case gives a FEN, the expected ordered feature vectors and an integer score.
Use direct inference for these cases. Normal search uses the classical
endgame evaluator on boards with five or fewer pieces. Reproduce the two
files with `python -m tools.learning.train synthetic --out DIR` in the locked
environment. [Integer PyTorch reference](../../tools/learning/network.py)

## Use a model in the engine

Use the full lowercase SHA-256 from the model manifest as the selection.
Place the verified export in `models/<sha256>.nnue` beside the console
executable, or set `MSHOGI_MODEL_DIR` to the directory that holds the
digest-named files. The engine verifies the file against the selected
digest and format before searching. A missing or invalid model produces an
error. The classical evaluator is the default.

The desktop includes the first qualified Chess evaluator. Select it with the
full model ID `b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc`.
This file is the exact format-version-2 re-encoding of F1's original export
`a2124a2b8b00873d2a3916ed66f20d626d32d6221c744fcdb1880271b39a756b`; its scores
are identical.
For a standalone console, point `MSHOGI_MODEL_DIR` at the
[bundled models directory](../../desktop/src-tauri/models/), or copy the
digest-named file beside the console as described above.

The first qualified generation is `36c869f30eae4658a6a36894f7ecb75c66726e28d79a2d1d67d716d50889efbb`.
Use `fetch-generation` with that ID to retrieve its match, model export,
checkpoint and datasets. Its frozen classical predecessor is
`33cf3c461b847826f3b4b0eb22d36f503b0f2677680c6ab253bb9ef4e28b4dfe`.
Use these two immutable generations as regression opponents for later Chess
learning campaigns.

- In the Chess shell, use `evaluator <sha256>`, then `eval` or
  `search <depth> <nodes>`. Use `evaluator classical` to switch back.
- In UCI, use `setoption name ChessEvaluator value <sha256>`.
  The engine reports the active identity and clears model-dependent analysis
  when it changes. [UCI adapter](../uci.md)
- In the desktop Chess evaluator field, enter the digest and apply it.
  Clear the field to select classical evaluation. Apply verifies the resource and retires earlier work before saving the selection. The document saves the
  selection for play and analysis. Returned search observations identify
  the evaluator that produced them. The normal Tauri build packages the digest-named files in
  `desktop/src-tauri/models/`. The host resolves its bundled resource directory on each
  platform. `MSHOGI_MODEL_DIR` can select an installed candidate directory.
- In an internal experiment, set a player's optional `chess_model` to the
  SHA-256. The request, resulting Chess telemetry and match report bind
  the selected identity to that participant. The strength CLI accepts
  `--chess-model` for Chess diagnostics and self-play, or
  `--candidate-model` and `--baseline-model` for matches. Each child
  resolves the same resource directory or its own sibling `models` directory.

For an inference check, copy the committed synthetic model to the resource
directory under the `model_sha256` in its known-answer vectors. This fixture
has no playing-strength qualification. Search always uses the classical
evaluation on boards with five or fewer pieces.

## Publish and retrieve

For learning assets that must survive the job, use `fit --publish`. It fetches
its dataset lineage and publishes checkpoints and exports to the
[durable learning store](learned-evaluation.md#durable-learning-assets). A root
passed to `fit` without `--publish` holds local files for tests. An immutable
asset's manifest is published last, after its files. The reader verifies each
file's SHA-256 and length. Identical retries reuse the existing bytes.

The same model binary can result from different training runs. Its base
manifest identifies the bytes, format and dimensions. Each export manifest
binds those bytes to a training ID, configuration, parent, datasets, selected
checkpoint and losses. Use the model SHA-256 and export ID together to retrieve
it with `fetch-model --root DIR MODEL_SHA EXPORT_ID`. The model is saved at
`DIR/models/MODEL_SHA/model.nnue`. `fetch-checkpoint --root DIR TRAINING_ID STEP`
retrieves the recorded state and settings at a specific step.

Use `record-generation --root DIR --record RECORD.json --publish` to preserve
an engine build and its role. The JSON object has these fields.

| Field | Value |
| --- | --- |
| `status` | `baseline`, `candidate` or `qualified` |
| `engine_revision` | Full Git revision of the engine |
| `parent_generation` | Record ID of the parent, or null |
| `candidate_generation` | Candidate record ID for a qualification, or null |
| `model` | `{"sha256":"…","export_id":"…"}` for a learned engine, or null for a baseline |
| `datasets` | Exact dataset lineage IDs from the export, in order (empty for a classical baseline) |
| `settings` | Engine build and match settings needed to reproduce this generation |
| `match` | Short qualification result with the frozen opponent and match evidence IDs, or null |

For a classical baseline, pass `--engine PATH` to preserve the executable.
Record the build target in `settings`. A qualification record keeps the linked
candidate's engine revision, model, ancestry and settings. Publish it after
qualification with the new match result. `fetch-generation --root DIR ID`
retrieves the record and the baseline executable if present. Follow the model
and checkpoint IDs in the retrieved manifests to restore the other files.

## Run on Google Cloud Batch

Use the existing [experiment setup](../experiments/gcp-novice-setup.md) and
[Batch configuration](../../tools/experiments/gcp.py). Set `IMAGE_TAG` to a
tag in the project Artifact Registry. Stage the trainer source and build it in
Cloud Build. The Dockerfile pins its Python base image.

```sh
CONTEXT=$(mktemp -d)
mkdir -p "$CONTEXT/tools/learning" "$CONTEXT/tools/experiments"
cp tools/learning/Dockerfile "$CONTEXT/Dockerfile"
cp tools/learning/*.py tools/learning/pyproject.toml tools/learning/uv.lock "$CONTEXT/tools/learning/"
cp tools/experiments/*.py "$CONTEXT/tools/experiments/"
gcloud builds submit "$CONTEXT" --project=mshogi --tag "$IMAGE_TAG"
```

Pin the trainer image by its resulting SHA-256 when creating the job. The
worker uses the locked CPU trainer and Cloud Storage client. It fetches
verified dataset shards and publishes complete checkpoints as it runs. A
Batch retry starts from the most recent published checkpoint.

Upload the exact settings file with a create-only write to the run's manifest
URI. Generate a one-task Batch request with
`python -m tools.learning.train batch-spec --settings SETTINGS.json --manifest GS_URI --image IMAGE_AT_DIGEST --cloud CLOUD.json > batch.json`.
Set `network` to `projects/mshogi/global/networks/mshogi-batch` and
`subnetwork` to `projects/mshogi/regions/us-central1/subnetworks/mshogi-batch-us-central1`
in the project's cloud configuration. This subnet provides access to the
registry and learning assets. The worker verifies the settings digest before
it trains. Submit with `gcloud batch jobs submit`
using `batch.json`. Keep diagnostic outputs under `runs/<task-id>/`, and
verify the VM is deleted when the job ends. The asset IDs printed by the
worker retrieve its durable outputs after logs expire.
