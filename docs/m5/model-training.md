# Chess model training and export

Train with the shard trainer of the
[generic learned-evaluation stack](learned-stack.md#trainer). It reads packed
self-play shards, trains any network shape of the template and writes a
format-2 export after each epoch. The
[learning program](learned-evaluation.md#first-chess-evaluator) defines the
reference features, targets and arithmetic. Architecture, data volume and
compute come from measured comparisons; strength at equal time decides.

## Run the fixture

Use Python 3.13 and the locked CPU environment. Run these commands from the
repository root.

```sh
python -m pip install uv==0.12.18
uv sync --project tools/learning --locked
WORK=$(mktemp -d)
cat > "$WORK/fit.json" <<JSON
{"shards": ["tools/learning/fixture/selfplay.shard"], "width": 16, "epochs": 2,
 "validation_modulus": 4}
JSON
uv run --project tools/learning --no-sync python -m tools.learning.fit "$WORK/fit.json" "$WORK/out"
```

`fit.json` in the output folder records the history and the selected epoch.
The selected `epoch-NNN-<sha256>.nnue` is the export to measure.

## Model file for Rust

The engine loads model format 2 only. The
[generic learned-evaluation stack](learned-stack.md#model-file-format-2)
describes the header, the payload and the overflow bounds that the loader
proves. `tools/learning/template.py` writes and decodes the same bytes.

## Measure a candidate

Play candidates at equal time with the shared
[campaign tools](learned-stack.md#campaigns): the adaptive screen against the
incumbent, then confirmation, regression and, with John's approval, the
formal test. Each game is replayed by the native runner. Its configuration
identity binds both executables, both models, the opening bank, the clock and
the CPU density. Inspect an interrupted or failed game against its evidence
before resuming a series. A `technical-review.json` beside a failed attempt
names `failure_sha256`, the technical `reason` and the `disposition`.
`unscored` keeps the failed attempt and advances the ordered sequence.
`retry-before-play` requires evidence that the game never started. For a
replayed flag or protocol issue, the review beside the game result names its
`report_sha256`. `genuine-clock-loss` requires a scored, verified clock
conclusion and a clean protocol record. A missing or mismatched disposition
leaves that observation pending.

## Use a model in the engine

New Chess engines, shell and UCI sessions, and desktop Chess games use the
qualified 64M export `0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49`.
The engine embeds and verifies these exact weights for standalone use. Each new
desktop document saves the digest for play and analysis.

To select another verified export, place `models/<sha256>.nnue` beside the
console executable, or set `MSHOGI_MODEL_DIR` to its directory. The engine
checks the complete file digest and format. An explicitly installed file with
a wrong digest produces an error. The desktop also includes F1. Select it with
`b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc`.
This file is the exact format-version-2 re-encoding of F1's original export
`a2124a2b8b00873d2a3916ed66f20d626d32d6221c744fcdb1880271b39a756b`; its scores
are identical.
For a standalone console, point `MSHOGI_MODEL_DIR` at the
[bundled models directory](../../desktop/src-tauri/models/), or copy the
digest-named file beside the console as described above.

Retrieve the qualified 64M generation record and its format-2 model export.
The generation record identifies the candidate, parent F1 and formal match.

```sh
python -m tools.learning.cli fetch-generation 5dce870fd4bc5e61c241d4e0006d2d87a12b3e158432b69477d4bf9434487731 --root ./chess-assets
python -m tools.learning.cli fetch-model 0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49 \
  5fa125a4b4d33c13f0ea03c296bf6bf3f20b43b5c06f2f8250f1153f56d8c3db --root ./chess-assets
```

The first qualified generation is `36c869f30eae4658a6a36894f7ecb75c66726e28d79a2d1d67d716d50889efbb`.
`fetch-generation ID --root DIR` retrieves the generation manifest, which names
its match, model export and datasets. For a `baseline` generation, it also
retrieves the frozen engine. F1's frozen classical predecessor is
`33cf3c461b847826f3b4b0eb22d36f503b0f2677680c6ab253bb9ef4e28b4dfe`.
Use `fetch DATASET_ID --root DIR` for F1's JSONL datasets. The 64M export
uses a packed dataset. Its export record gives the `training.corpus` manifest
under `sources/self-improvement-556-stages-v1/datasets/f1-1250-v2/audit-64000000.json`
in the Chess registry. Retrieve that manifest and its referenced packed shards.
[Packed corpus format](learned-stack.md)

To retrieve F1's historical format-1 bytes, copy the immutable object and
verify the complete file against its SHA-256. For current engines, select
the bundled format-2 copy above.

```sh
f1=a2124a2b8b00873d2a3916ed66f20d626d32d6221c744fcdb1880271b39a756b
registry=gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1
gcloud storage cp "$registry/models/$f1/model.nnue" "$f1.nnue"
printf '%s  %s\n' "$f1" "$f1.nnue" | shasum -a 256 -c -
```

- In the Chess shell, use `evaluator <sha256>`, then `eval` or
  `search <depth> <nodes>`. Use `evaluator classical` to select the frozen classical evaluation.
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

Use `python -m tools.learning.cli` with `--root DIR` (a local cache) for
these commands. Add `--publish` to write to the
[durable learning store](learned-evaluation.md#durable-learning-assets).
Each asset's manifest is published last, after its files. The reader verifies
each file's SHA-256 and length. Identical retries reuse the existing bytes.

- `record-model --model FILE.nnue --training T.json --selection S.json`
  publishes a format-2 model and one export record. `training` holds
  `datasets` (the dataset IDs) and `config` with `parent_generation`.
  `selection` records how the export was chosen. The same model bytes can
  have several exports.
- `fetch-model MODEL_SHA EXPORT_ID` verifies a format-2 export, saves the model at
  `DIR/models/MODEL_SHA/model.nnue` and prints the export record.
- `record-generation --record RECORD.json [--engine PATH]` preserves an engine
  build and its role. `fetch-generation ID` retrieves it.

The generation record has these fields.

| Field | Value |
| --- | --- |
| `status` | `baseline`, `candidate` or `qualified` |
| `engine_revision` | Full Git revision of the engine |
| `parent_generation` | Record ID of the parent, or null |
| `candidate_generation` | Candidate record ID for a qualification, or null |
| `model` | `{"sha256":"…","export_id":"…"}` for a learned engine, or null for a baseline |
| `datasets` | The dataset IDs of the model export, in order (empty for a classical baseline) |
| `settings` | Engine build and match settings needed to reproduce this generation |
| `match` | Short qualification result with the frozen opponent and match evidence IDs, or null |

For a classical baseline, pass `--engine PATH` to preserve the executable.
Record the build target in `settings`. A qualification record keeps the linked
candidate's engine revision, model, ancestry and settings. Records of earlier
generations stay readable; F1's original export is format 1, and the
bundled model is its exact format-2 re-encoding.

## Run on Google Cloud Batch

Use the `fit` operation of the stack (see
[Google Cloud Batch](learned-stack.md#google-cloud-batch)) with the pinned
stack image and the project's network settings.
