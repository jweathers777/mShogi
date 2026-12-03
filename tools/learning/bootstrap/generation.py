"""Deterministic production slices, with original games preserved before deduplication."""

import collections
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import random
import time

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, generate

SEED = 555
CHUNK = 16


def load_catalog(store, cfg):
    data = store.get(cfg.get('openings_key', 'openings.json.gz'))
    if digest(data) != cfg['openings_sha256']:
        raise ValueError('reserved opening catalog digest differs')
    return decode(gzip.decompress(data))


def play_limits(starts):
    # Each eight consecutive entries contain four starts per opening source.
    # Choose one strong trajectory from each source in every complete group.
    rng = random.Random(SEED)
    strong = set()
    for i in range(0, len(starts), 8):
        for parity in range(2):
            candidates = list(range(i + parity, min(i + 8, len(starts)), 2))
            if candidates:
                strong.add(rng.choice(candidates))
    return strong


def audit_end(starts):
    eligible = 0
    for i, row in enumerate(starts):
        eligible += generate.partition(row['family']) == 'train'
        if eligible == 256:
            return (i // CHUNK + 1) * CHUNK
    raise ValueError('fewer than 256 training trajectories')


def settings(strong, teacher):
    return dict(
        play_nodes=16384 if strong else 4096,
        play_depth=10 if strong else 8,
        teacher_nodes=teacher,
        teacher_depth=16,
        max_plies=500,
        table_mb=4,
    )


def game_source(revision, opening, limits):
    return digest(encode(dict(revision=revision, opening=opening, settings=limits)))


def play_one(task):
    import mshogi_learning as native

    index, opening, strong, teacher = task
    limits = settings(strong, teacher)
    seed = int(digest(encode([SEED, opening['id']]))[:16], 16)
    (game,) = native.generate_games([generate.position(opening)], [seed], limits)
    return dict(
        index=index,
        opening_id=opening['id'],
        seed=seed,
        settings=limits,
        game=game,
        source_sha256=game_source(native.REVISION, opening, limits),
    )


def check_game(row, index, op, limits, revision, *, verify_original=False):
    expected = game_source(revision, op, limits)
    seed = int(digest(encode([SEED, op['id']]))[:16], 16)
    if (row['index'], row['opening_id'], row['settings'], row['seed']) != (
        index,
        op['id'],
        limits,
        seed,
    ):
        raise ValueError(f'game identity or full settings differ at {index}')
    if row.get('source_sha256') == expected:
        return expected
    if 'source_sha256' in row or not verify_original:
        raise ValueError(
            f'game uses a different opening, revision or production setting at {index}'
        )
    # The initial image recorded original moves and native features before it
    # recorded a per-game source hash. Replay those frozen observations once.
    import mshogi_learning as native

    game = row['game']
    root = generate.position(op)

    def history(plies):
        return dict(root, moves=root.get('moves', []) + game['moves'][:plies])

    samples = game['samples']
    observed = native.encode_roots(
        [history(sample['ply']) for sample in samples] + [history(len(game['moves']))]
    )
    if any(
        sample['inputs'] != list(inputs)
        for sample, inputs in zip(samples, observed[:-1], strict=True)
    ):
        raise ValueError(
            f'original samples disagree with replay from the declared opening at {index}'
        )
    return expected


def encoded(rows):
    return gzip.compress(b''.join(encode(row) for row in rows), compresslevel=6, mtime=0)


def load_chunk(store, index):
    return [decode(line) for line in gzip.decompress(store.get(chunk_key(index))).splitlines()]


def chunk_key(start):
    return f'games/{start:06}.jsonl.gz'


def summary(rows):
    counts = collections.Counter()
    for row in rows:
        game = row['game']
        counts.update(
            games=1,
            plies=len(game['moves']),
            samples=len(game['samples']),
            fallback=len(game['fallback_plies']),
            concluded=int(game['outcome'] is not None),
        )
        counts['play_nodes'] += sum(work[1] for work in game['play_work'])
        counts['teacher_nodes'] += sum(work[2] for work in game['teacher_work'])
    return dict(counts)


def tasks(starts, strong, begin, end, teacher, force_strong=False):
    for index in range(begin, end):
        row = starts[index]
        # Fixed assessment labels on all validation/test rows across waves.
        tier = teacher if generate.partition(row['family']) == 'train' else 131072
        yield index, row, force_strong or index in strong, tier


def calibrate(store, cfg):
    cat = load_catalog(store, cfg)
    starts = cat['starts']
    strong = play_limits(starts)
    frozen = list(tasks(starts, strong, 0, CHUNK, 131072))
    measurements = []
    hashes = set()
    for size in (1, 2, 4):
        t = time.monotonic()
        with ThreadPoolExecutor(size) as pool:
            rows = list(pool.map(play_one, frozen))
        seconds = time.monotonic() - t
        data = encoded(rows)
        hashes.add(digest(data))
        measurements.append(dict(workers=size, seconds=seconds, **summary(rows)))
    if len(hashes) != 1:
        raise ValueError('parallelism changed deterministic production games')
    assets.put(store, chunk_key(0), data)
    result = dict(
        measurements=measurements,
        sha256=digest(data),
        audit_end=audit_end(starts),
        workers=min(measurements, key=lambda x: x['seconds'])['workers'],
    )
    assets.put(store, 'calibration.json', encode(result))
    return result


def produce(store, cfg, task_index):
    import mshogi_learning as native

    if native.REVISION != cfg['revision']:
        raise ValueError('wrong production engine')
    cat = load_catalog(store, cfg)
    starts = cat['starts']
    strong = play_limits(starts)
    first, end, step = cfg['first'], cfg['end'], cfg['tasks'] * CHUNK
    if first % CHUNK or not 0 <= first < end <= len(starts):
        raise ValueError('invalid production slice')
    counts = collections.Counter()
    with ThreadPoolExecutor(cfg['workers']) as pool:
        for i in range(first + task_index * CHUNK, end, step):
            if store.exists(chunk_key(i)):
                rows = load_chunk(store, i)
                expected = list(
                    tasks(
                        starts,
                        strong,
                        i,
                        min(i + CHUNK, end),
                        cfg['teacher_nodes'],
                        cfg.get('force_strong', False),
                    )
                )
                for row, (ix, op, high, tier) in zip(rows, expected, strict=True):
                    check_game(row, ix, op, settings(high, tier), cfg['revision'])
            else:
                work = tasks(
                    starts,
                    strong,
                    i,
                    min(i + CHUNK, end),
                    cfg['teacher_nodes'],
                    cfg.get('force_strong', False),
                )
                rows = list(pool.map(play_one, work))
                assets.put(store, chunk_key(i), encoded(rows))
            counts.update(summary(rows))
            print(json.dumps(dict(chunk=i, task=task_index, games=counts['games'])), flush=True)
    return dict(counts=dict(counts), task=task_index)
