# Training datasets

The training tools use mShogi's Chess rules and classical search to play and
label games. A trainer can read the resulting split shards without building
the engine. The [learning program](learned-evaluation.md#data-and-targets)
defines the bootstrap sampling and feature encoding.

## Read the fixture

Run these commands from the repository root in a Python 3.11 or later virtual
environment. Cloud reads and writes use Google application default credentials.

```sh
python -m pip install -r tools/experiments/requirements.txt
DATASET=$(cat tools/learning/fixture/dataset-id)
python -m tools.learning.cli fetch --root runs/learning-cache "$DATASET"
```

The [fixture identity](../../tools/learning/fixture/dataset-id) selects one
immutable dataset with rows in each partition. For each dataset, join a
sample's `game_id` to `games.opening_id` and then to `openings.id`. A ply
is a zero-based index into that game's continuation after the opening.
The row describes the position **before** the move. Its two input lists
hold the sorted piece-square indices for the mover and opponent. The
teacher score and game result both use the mover's perspective. The game
keeps the original outcome and first player's score (0, 1 or 2 half-points).

```python
from pathlib import Path
from tools.learning.assets import Dataset, ancestry

root = Path("runs/learning-cache")
identity = Path("tools/learning/fixture/dataset-id").read_text().strip()
data = Dataset(root, identity)
for row in data.rows("train"):
    mover, opponent = row["inputs"]
    cp, result = row["teacher_cp"], row["result_to_move"]
```

Use `validation` for model selection and `test` for the held-out evaluation.
For a generation with parents, iterate `ancestry(root, [identity])` and read
the same partition from each returned dataset once. Keep the dataset ID with
its game ID when joining source records across generations.

See [model training and export](model-training.md) for fit and resume commands.

## Generate and publish

Build the training-only PyO3 module from a clean Git checkout with the
repository Rust toolchain. The build records the engine revision. Keep
the Python version and zlib version from the manifest when reproducing
the compressed bytes. The engine uses one thread, fixed node and depth
limits, and fresh search state for each play and teacher request. No
wall-clock observation enters the output.

```sh
python -m pip install ./tools/learning/native
python -m tools.learning.cli generate --root runs/learning-cache \
  --openings tools/learning/fixture/openings.json \
  --reserved tools/learning/fixture/reserved.json \
  --settings tools/learning/fixture/settings.json --seed 552
python -m tools.learning.cli publish --root runs/learning-cache DATASET_ID
```

Use the ID printed by `generate` for `DATASET_ID`. Publication writes
create-only objects under
`gs://mshogi-experiments-216675633801/learning/chess/mshogi.chess.match.v1/datasets/`.
It verifies an existing object on retry and writes the manifest last. The
ID is the SHA-256 of the canonical manifest bytes. Each gzipped JSON Lines
shard has a recorded SHA-256, byte length and row count. The reader checks the
manifest and each requested shard. Fetch also retrieves and verifies the parent
datasets. The published data remains available after local cache cleanup.

The input catalogs use a nonempty `openings` array with unique IDs. Supply
screened, seeded roots from the [strength openings tool](strength-harness.md)
or legal fixture lines. A Chess opening can start from the standard position,
an imported `fen`, or a canonical `record` with its history intact. It can
then give coordinate `moves`. The two catalogs, their source metadata and
file digests are retained. Pass a stable `family` or `group` for descendants
and color reversals. When each opening is its own family, the ID suffices.
Reserve qualification families and roots before generating the data. Use the
exact catalog written by `tools.strength.cli openings --game chess --out
QUALIFICATION.json` with the screening settings from the approved match
proposal. Its rows carry `id`, `group`, and the canonical `record`. Pass
that file directly to the dataset command as `--reserved QUALIFICATION.json`
and to the strength match as `--openings QUALIFICATION.json`. A full match
configuration with nested `root.record` entries is a different file format.

Use the settings file to choose `play_nodes`, `teacher_nodes`, `play_depth`,
`teacher_depth`, `table_mb`, and `max_plies`. The teacher gets a larger node
budget and at least the play depth. A play search interrupted before depth one
uses the first legal move in UCI coordinate order and records the fallback
ply. A teacher must have a finite score from a completed iteration. The game
shard records all play work as `[completed depth, nodes]` and teacher work as
`[ply, completed depth, nodes]`. Node counts include interrupted iterations.
Unfinished games keep their histories and yield no labeled samples.

The seed and opening ID determine the sampled ply in each two-ply interval.
The family hash assigns 80% of buckets to train and 10% each to validation
and test. The splitter removes all current inputs that occur in different
partitions and retains the first copy within one partition. It treats input
identity as the ordered pair of sparse vectors, so rights and counters that
the model omits cannot defeat the check. Reserved families, IDs and root
inputs exclude whole opening trajectories. A reserved input encountered later
also excludes that sample. Counts and skip reasons appear in the manifest.

Pass `--parent ID` for each earlier dataset to be combined (fetch it into
the same cache first), and `--parent-generation ID` when the producing
engine descends from a model generation. The generator inherits reservations,
checks opening IDs and root assignments, and drops samples already present
in any ancestral partition. It rejects parents whose existing data conflict.
Read each accepted lineage through the ancestry iterator.


## Earlier campaign records

The MSH-55.5 classical corpus and both MSH-55.6 campaigns kept their
settings, banks, game chunks and decisions in their source folders under
`learning/chess/mshogi.chess.match.v1/sources/`. Their datasets remain
readable with `fetch`. New self-play data uses the packed shards of the
[generic stack](learned-stack.md#self-play-generator), and campaigns use the
[shared campaign tools](learned-stack.md#campaigns). The constants of each
finished campaign and the replay of its stored decisions are in
[`tools/learning/campaigns/`](../../tools/learning/campaigns/).

## Learn from a frozen Chess generation

The native training module can use the exact exported evaluator for both
colors. Pass its bytes and SHA-256 ID to `learned_games`. The game records
the ordinary engine moves, claim or terminal outcome, seed and work. An
unfinished trajectory supplies no outcome targets. The regular small-ending
fallback still applies.

Pass the full pre-move history to `judge_roots` for a learned search target,
or to `judge_classical_roots` for a classical control. The ordinary playing
engine can keep a move and score from an interrupted search iteration. A
teacher query replays the last completed depth with a fresh table. It returns
the completed score and action, bounded search score, realized depth, and
separate node counts for the initial search and replay. Use the actual mover's
perspective when combining a finite teacher score with a game outcome.

### Project a forced action to a search leaf

Use `project_roots` with the exact frozen Chess model, full history and
a fresh table for each query. Its returned PV comes from the completed
iteration. Replay it under the authoritative rules. The search can describe
a continuation beyond a dead position. The projection stops at the automatic
outcome and marks that line ineligible. A terminal, claim, checked tip,
small-ending fallback or failed signed static equality cannot become an
ordinary training leaf.

For two distinct legal actions from the same pre-move root, apply each action
before searching. Trace the shallow PV from this child. If the child PV has
`n` moves, the leaf's mover score must be multiplied by `(-1)^(1+n)` to
return to the original mover. A separate, deeper search from that same
child supplies the target. Negate its completed score once and clip the
target to ±800 cp before converting it to a probability. The deep PV can
differ from the shallow PV. The target measures the forced action at a
larger budget. It does not measure an observed result at the tip.
