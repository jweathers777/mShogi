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


## Parallel classical bootstrap

The Chess bootstrap reserves training, development and qualification opening
families before generation. The original source catalog retains complete move
prefixes. The native producer runs one independent game per fixed seed.
Generation tasks store small ordered chunks, including the complete moves,
outcome, actual search work and original labels. The merge worker verifies
opening IDs and seeds, then sends the games through the same family reservation
and global input deduplication as serial generation. A later dataset can name
the prefix dataset as its parent. Independent validation and qualification
families remain reserved across generations.

A merge takes the `first` and exclusive `end` indexes, the parent dataset
IDs and a `producers` list. Each producer entry identifies the original Batch
settings by `uri` and `sha256`. The worker retains a verified copy under
`producers/<sha256>.json` in the durable source prefix. The published dataset
records each game's source settings, complete opening identity and original
chunk digest. Early production chunks that predate source identities also
undergo native replay of every stored input and the complete continuation.

Each Batch job reads a content-identified JSON settings object. It identifies
the operation, frozen revision, pinned image, durable source prefix, temporary
evidence prefix and operation settings. A production job takes `first` and
exclusive `end` catalog indexes, task count, workers per task, teacher nodes
and opening catalog digest. The task index chooses disjoint chunks. Rerunning
the same job reads completed chunks and checks their settings before resuming.
Density calibration compares their exact bytes at each worker count.

To reconstruct the Batch specification from a retained settings object, supply
the project cloud configuration with the machine, subnet and wall limit. Upload
the exact settings bytes to the named URI before submission.

```sh
python -m tools.learning.bootstrap.batch --settings settings.json \
  --manifest "$MANIFEST_URI" --cloud cloud.json --tasks 8 > batch.json
gcloud batch jobs submit "$JOB" --config=batch.json --location=us-central1 --project=mshogi
```

The [bootstrap worker recipe](../../tools/learning/bootstrap/Dockerfile) uses
the frozen Linux Chess engine, native producer and classical search helper.
To build a new worker, put that Dockerfile at the root of a scratch Cloud Build
context. Copy `tools/learning/bootstrap/` into the context as `bootstrap/`
and copy the five Python modules named by the recipe beside it. Use Cloud
Build and record the resulting digest in the settings object. When changing the research-only Rust helper, use the
[native helper recipe](../../tools/learning/bootstrap/Dockerfile.native). It
builds the example on the frozen engine revision and copies the resulting
executable into the existing worker. Its context contains a compressed bare
clone named `frozen.tgz` (top directory `frozen.git`), vendored Cargo crates
in `vendor.tgz` (top directory `vendor`), an offline Cargo source configuration
that points to `/vendor`, the Chess example source and `performance.py`. The
native producer and the playing engine continue to come from the frozen
worker image. The baseline
generation carries the verified original executable. Keep the durable source
and model information as specified in the [learning program](learned-evaluation.md#durable-learning-assets).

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

The iteration worker joins archived labels by dataset, game and ply. Its
paired study preserves genuine agreement when a new game reaches an earlier
same-role position. The standard child dataset stores novel sample vectors
and inherits the earlier sample through its parent when the vector repeats.
The durable paired observations retain the new teacher and outcome in both
cases. Ordinary sample, game and opening joins use the original stable family
ID. The game also records the cluster used to group transposed histories.
The sealed cohort has a structural membership projection that can be read
independently of its targets.


For an approved iteration job, retain its worker settings and cloud JSON.
Install the local controller dependencies from
`tools/experiments/requirements-controller.txt`. Submit from the repository root:

```sh
python -m tools.learning.iteration.batch submit --job "$JOB" \
  --settings settings.json --cloud cloud.json
```

The controller adds the project's `mshogi-batch-events` topic to the actual
Batch specification, stores the configuration under `jobs/<job-name>/` and
blocks on the UID-filtered Pub/Sub subscription. The terminal event causes
one authoritative status read and releases the subscription. Attach the
blocking command to the owning session's completion wake. After a local
interruption, reconnect with `python -m tools.learning.iteration.batch wait
--job "$JOB"`. Resume dependent work from the recorded terminal receipt.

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

The [leaf study](../../tools/learning/leaf/data.py) stores the real training
games and their seeds in a standard child dataset. It records the assigned
training split directly. Use its registered families and role map. Do not
derive a split by hashing a later transposition representative. The fresh
monitor and move banks are reserved separately. The child has no new scalar
rows. Its provenance links the pairs, original games, monitor and raw search
work under the immutable source folder. Read that projection to train on
the sibling tips. Only a played history supplies an observed result.

For an approved leaf job, use the same controller dependencies and topic as
above. Use `python -m tools.learning.leaf.launch "$JOB" --settings
settings.json --cloud cloud.json` to submit. Reconnect to an existing job
with `python -m tools.learning.leaf.launch "$JOB"`. The terminal receipt
records the actual job UID and completion source. A failed event returns a
nonzero exit code. Reuse completed shards and their original model and
opening identities before retrying an incomplete range.
