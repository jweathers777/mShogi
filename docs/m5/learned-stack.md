# Generic learned-evaluation stack

One sparse network, one self-play generator and one trainer for every game.
Chess uses the stack now. Other games add a feature map, a packed record and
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

Search uses the classical evaluator on boards with five or fewer pieces.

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

## Self-play generator

`cargo run --release -p mshogi-search --example selfplay -- OPENINGS.jsonl OUT.shard --games FIRST..END --nodes N [--random-plies R] [--seed S] [--max-plies P] [--threads T] [--model FILE.nnue]`

- Each line of the catalog has an optional `fen` and optional `moves`.
- Game `g` starts from line `g mod lines`. Then it plays 0 to R uniformly
  random legal moves. A fixed generator seeded by `S` and `g` selects them.
- Each move is a fixed-node search by the named model, or by the classical
  evaluator. One search table is kept for each game.
- A position is kept if it has more than five pieces, the side to move is not
  in check, the chosen move is quiet, and the score is finite and not a mate
  score. Its labels are the playing search's score and the game result.
- Positions of unfinished games are dropped.
- The output does not depend on the thread count. A dataset of N positions is
  the first N records of consecutive shards. Thus every smaller stage is a
  prefix of a larger stage.

A shard is the magic `MSHSHRD` and a zero byte, version 1 (u32), the header
length (u32), a JSON header, and the records. The header holds the settings,
the evaluator identity and the generator counts (searches, nodes, skips by
reason, results). A Chess record (`mshogi.chess.packed-38.v1`) is 38 bytes:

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

## Trainer

`python -m tools.learning.fit CONFIG.json OUT_DIR [--resume]`

The configuration needs `shards` and `width`. Optional fields and defaults
are in [`fit.py`](../../tools/learning/fit.py): `positions` (dataset prefix),
feature map, activation, output buckets, bypass, batch size, epochs, Adam
learning rate with exponential decay to `final_learning_rate`,
`outcome_weight` (default 0.25), `score_scale` and `device`. The target is
`(1 − w) × sigmoid(score × k) + w × result`, with
`k = ln 10 × 0.95 / 400`. The prediction is `sigmoid(output × k × score_scale)`.
Games whose number hashes (SplitMix64) to zero modulo `validation_modulus`
(default 64) are held out. Training drops every position that also occurs in
a validation game. Each epoch writes a checkpoint and a format-2 export. `fit.json`
records the history, the selected epoch (lowest validation loss), throughput
and dataset statistics. Loss describes; strength decides.

`initialize_from` starts from an export with the same feature map and the
same or a smaller size. Extra lanes get zero head weights, buckets copy the
source, and a new bypass starts at zero. A source outside the new model's
weight limits is rejected. With the same activation, the start gives the
source's exact scores; a test checks this for F1 in a width-128,
eight-bucket, bypass model.

## Google Cloud Batch

[`stack.py`](../../tools/learning/stack.py) runs three operations from one
image built from [`Dockerfile.stack`](../../tools/learning/Dockerfile.stack):

- `speed`: fixed-work node rate of the classical evaluator, F1 and the
  candidate architectures A1, A2 and A2 with King buckets (random weights)
  on one thread;
- `generate`: one shard for each task; set `dataset`, `openings` (`key` and
  `sha256` under the store), `first_game`, `games_per_task`, `nodes`,
  `random_plies`, `seed` and `model` (a bundled model ID, or null for
  classical);
- `fit`: one task; set `name`, `shards` (keys) and the trainer `config`.

Datasets and fits are learning assets under
`gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/stack-v1/`.
Task reports are run evidence under `runs/MSH-306/`. Build the image from a
committed revision:

```sh
CTX=$(mktemp -d)
git archive HEAD | tar -x -C "$CTX"
cp tools/learning/Dockerfile.stack "$CTX/Dockerfile"
gcloud builds submit "$CTX" --project=mshogi --region=us-central1 \
  --machine-type=e2-highcpu-8 \
  --tag "us-central1-docker.pkg.dev/mshogi/mshogi-experiments/stack:$(git rev-parse --short=12 HEAD)"
```

Pin the image by digest in the settings. Submit with
`python -m tools.learning.stack submit --job NAME --settings S.json --cloud C.json`
from an environment that has the learning dependencies and
`tools/experiments/requirements-controller.txt` (the wait uses Pub/Sub).
Use the network settings of [model training](model-training.md#run-on-google-cloud-batch).
