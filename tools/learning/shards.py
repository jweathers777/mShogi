"""Packed self-play shards: reading, Chess feature decoding and dataset statistics.

`crates/mshogi-search/examples/selfplay` writes one shard for a contiguous
range of games. A dataset of N positions is the first N records of the
shards in game order, so every smaller stage is a prefix of a larger one.
"""
import json
import struct
from pathlib import Path

import numpy as np

from . import chess_template

MAGIC = b'MSHSHRD\0'
VERSION = 1
CHESS_PACKING = 'mshogi.chess.packed-38.v1'
CHESS = np.dtype([('occupancy', '<u8'), ('pieces', 'u1', 16), ('side', 'u1'), ('result', 'u1'),
                  ('score', '<i2'), ('ply', '<u2'), ('line', '<u4'), ('game', '<u4')])
assert CHESS.itemsize == 38


def read(path):
    """Header and records of one shard."""
    data = Path(path).read_bytes()
    magic, version, size = struct.unpack_from('<8sII', data)
    if magic != MAGIC or version != VERSION:
        raise ValueError(f'not a version {VERSION} shard: {path}')
    header = json.loads(data[16:16 + size])
    if header['packing'] != CHESS_PACKING or header['record_bytes'] != CHESS.itemsize:
        raise ValueError(f'unsupported packing {header["packing"]}')
    records = np.frombuffer(data, CHESS, offset=16 + size)
    if len(records) != header['positions']:
        raise ValueError(f'truncated shard: {path}')
    return header, records


def dataset(paths, positions=None):
    """The first `positions` records of shards that cover consecutive games."""
    headers, parts, end = [], [], None
    for path in paths:
        header, records = read(path)
        first, last = header['games']
        if end is not None and first != end:
            raise ValueError(f'shards are not consecutive at game {first}')
        if headers and any(header[k] != headers[0][k] for k in
                           ('profile', 'packing', 'evaluator', 'nodes', 'random_plies', 'seed')):
            raise ValueError(f'shard settings differ: {path}')
        headers.append(header)
        parts.append(records)
        end = last
    records = np.concatenate(parts) if parts else np.zeros(0, CHESS)
    if positions is not None:
        if positions > len(records):
            raise ValueError(f'only {len(records)} positions available')
        records = records[:positions]
    return headers, records


def chess_board(records):
    """Squares (a1 = 0, padded with 64), colors and kinds of up to 32 pieces."""
    bits = ((records['occupancy'][:, None] >> np.arange(64, dtype=np.uint64)) & 1).astype(bool)
    squares = np.argsort(~bits, axis=1, kind='stable')[:, :32]
    nibbles = np.stack([records['pieces'] & 15, records['pieces'] >> 4], axis=2).reshape(-1, 32)
    present = np.arange(32) < bits.sum(1)[:, None]
    squares = np.where(present, squares, 64)
    return squares, (nibbles // 6).astype(np.int64), (nibbles % 6).astype(np.int64), present


def chess_inputs(records, feature_map, output_buckets):
    """Mover-first bucketed input indices [n, 2, 32] padded with the template's
    padding index, and the output bucket of each record."""
    squares, colors, kinds, present = chess_board(records)
    royal = chess_template.ROYAL_BUCKETS[feature_map]
    pad = royal * chess_template.INPUTS
    out = np.empty((len(records), 2, 32), np.int64)
    side = records['side'].astype(np.int64)
    for slot in range(2):
        perspective = side if slot == 0 else 1 - side
        p = perspective[:, None]
        king = np.where(present & (kinds == 5) & (colors == p), squares, 0).max(1)
        if feature_map == chess_template.PIECE_SQUARE:
            bucket, mirror = np.zeros_like(king), np.zeros_like(king)
        else:
            relative = king ^ (56 * perspective)
            bucket = np.minimum(np.array([0, 1, 2, 2, 3, 3, 3, 3])[relative // 8], 3)
            mirror = (relative % 8 >= 4).astype(np.int64)
        index = (bucket[:, None] * chess_template.INPUTS + (6 * (colors != p) + kinds) * 64
                 + (squares ^ (56 * p) ^ (7 * mirror[:, None])))
        out[:, slot] = np.where(present, index, pad)
    count = present.sum(1)
    buckets = np.minimum((count - 1) * output_buckets // chess_template.MAX_PIECES, output_buckets - 1)
    return out, buckets


def statistics(records, headers=()):
    """Yield and diversity of a dataset. Unique positions are counted by the
    model input (board and side to move)."""
    key = np.ascontiguousarray(np.stack([records['occupancy'],
                                         records['pieces'].view('<u8')[:, 0],
                                         records['pieces'].view('<u8')[:, 1],
                                         records['side'].astype(np.uint64)], axis=1))
    unique = len(np.unique(key.view(np.dtype((np.void, 32))))) if len(records) else 0
    counts = {}
    for header in headers:
        for name, value in header['counts'].items():
            counts[name] = counts.get(name, 0) + value
    pieces = np.bitwise_count(records['occupancy']) if len(records) else np.zeros(0)
    searched = counts.get('searches', 0)
    return dict(
        positions=len(records), unique_positions=unique, duplicates=len(records) - unique,
        games=len(np.unique(records['game'])), opening_lines=len(np.unique(records['line'])),
        yield_of_searches=len(records) / searched if searched else None,
        decided_share=float(np.mean(records['result'] != 1)) if len(records) else None,
        pieces_histogram=np.bincount(pieces, minlength=33).tolist(), generator_counts=counts)


def overlap(a, b):
    """Share of `a`'s unique positions that also occur in `b`."""
    def keys(r):
        k = np.ascontiguousarray(np.stack([r['occupancy'], r['pieces'].view('<u8')[:, 0],
                                           r['pieces'].view('<u8')[:, 1],
                                           r['side'].astype(np.uint64)], axis=1))
        return np.unique(k.view(np.dtype((np.void, 32))))
    ka = keys(a)
    return float(np.isin(ka, keys(b)).mean()) if len(ka) else 0.0
