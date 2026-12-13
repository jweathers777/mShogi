"""Packed self-play shards: reading, Chess feature decoding and dataset statistics.

`crates/mshogi-search/examples/selfplay` writes one shard for a contiguous
range of games. A dataset of N positions is the first N records of the
shards in game order, so every smaller stage is a prefix of a larger one.
"""
import json
import struct
from pathlib import Path

import numpy as np

from . import chess_template, chu_template, shogi_template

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
    dtype = {CHESS_PACKING: CHESS, shogi_template.PACKING: shogi_template.DTYPE,
             chu_template.PACKING: chu_template.DTYPE}.get(header['packing'])
    if dtype is None or header['record_bytes'] != dtype.itemsize:
        raise ValueError(f'unsupported packing {header["packing"]}')
    records = np.frombuffer(data, dtype, offset=16 + size)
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
                           ('profile', 'packing', 'evaluator', 'nodes', 'random_plies', 'seed',
                            'max_plies', 'openings')):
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


def inputs(records, feature_map, output_buckets):
    if records.dtype == chu_template.DTYPE:
        return chu_template.inputs(records, feature_map, output_buckets)
    if records.dtype == shogi_template.DTYPE:
        return shogi_template.inputs(records, feature_map, output_buckets)
    return chess_inputs(records, feature_map, output_buckets)


def keys(records):
    """The mover-relative board, packed into 32 bytes (two squares per byte).

    A rank flip with colors and turn reversed gives the same model input.
    Fixed-size chunks bound the working arrays on the larger datasets.
    """
    if records.dtype == chu_template.DTYPE:
        return chu_template.keys(records)
    if records.dtype == shogi_template.DTYPE:
        return shogi_template.keys(records)
    packed = np.empty((len(records), 32), dtype=np.uint8)
    for start in range(0, len(records), 16384):
        batch = records[start:start + 16384]
        squares, colors, kinds, present = chess_board(batch)
        side = batch['side'][:, None]
        square = squares ^ (56 * side)
        piece = 1 + kinds + 6 * (colors != side)
        row, column = np.nonzero(present)
        board = np.zeros((len(batch), 64), np.uint8)
        board[row, square[row, column]] = piece[row, column]
        packed[start:start + len(batch)] = board[:, ::2] | (board[:, 1::2] << 4)
    return packed.view(np.dtype((np.void, 32))).ravel()


def statistics(records, headers=()):
    """Yield and diversity of a dataset. Unique positions are counted by the
    model input (board and side to move)."""
    unique = len(np.unique(keys(records))) if len(records) else 0
    counts = {}
    for header in headers:
        for name, value in header['counts'].items():
            counts[name] = counts.get(name, 0) + value
    if 'board' in records.dtype.names:
        pieces = np.count_nonzero(records['board'], axis=1)
    else:
        pieces = np.bitwise_count(records['occupancy'])
    searched = counts.get('searches', 0)
    return dict(
        positions=len(records), unique_positions=unique, duplicates=len(records) - unique,
        games=len(np.unique(records['game'])), opening_lines=len(np.unique(records['line'])),
        yield_of_searches=sum(h['positions'] for h in headers) / searched if searched else None,
        decided_share=float(np.mean(records['result'] != 1)) if len(records) else None,
        pieces_histogram=np.bincount(pieces, minlength=33).tolist(), generator_counts=counts)


def overlap(a, b):
    """Share of `a`'s unique positions that also occur in `b`."""
    ka = np.unique(keys(a))
    return float(np.isin(ka, np.unique(keys(b))).mean()) if len(ka) else 0.0
