"""Chu board features preserve promoted origins and active Lion protection."""

import numpy as np

from . import template

PROFILE = 'mshogi.chu.jcsa2019.v1'
PIECE_SQUARE = 'mshogi.chu.origin-protection-11808.v1'
ROYAL_BUCKETS = {PIECE_SQUARE: 1}
INPUTS = 2 * 41 * 144
MAX_PIECES = 92
PACKING = 'mshogi.chu.origin-protection-160.v1'
DTYPE = np.dtype(
    [
        ('board', 'u1', 144),
        ('side', 'u1'),
        ('result', 'u1'),
        ('score', '<i4'),
        ('ply', '<u2'),
        ('line', '<u4'),
        ('game', '<u4'),
    ]
)


def make(width, feature_map=PIECE_SQUARE, **components):
    return template.Template(
        inputs=INPUTS,
        max_active=MAX_PIECES,
        profile=PROFILE,
        feature_map=feature_map,
        width=width,
        royal_buckets=ROYAL_BUCKETS[feature_map],
        **components
    )


def inputs(records, feature_map, output_buckets):
    """Mover-first perspectives. Empty slots contain the shared padding index."""
    if feature_map != PIECE_SQUARE:
        raise ValueError('unsupported Chu feature map')
    out = np.full((len(records), 2, MAX_PIECES), INPUTS, dtype=np.int64)
    rows, squares = np.nonzero(records['board'])
    codes = records['board'][rows, squares].astype(np.int64) - 1
    counts = np.bincount(rows, minlength=len(records))
    if np.any(codes >= 82) or np.any(counts > MAX_PIECES) or np.any(records['side'] > 1):
        raise ValueError('invalid packed Chu board')
    columns = np.arange(len(rows)) - (np.cumsum(counts) - counts)[rows]
    for slot in (0, 1):
        perspective = records['side'][rows] ^ slot
        identity = (codes // 41 ^ perspective) * 41 + codes % 41
        out[rows, slot, columns] = identity * 144 + np.where(perspective, 143 - squares, squares)
    return out, np.maximum(0, counts - 1) * output_buckets // MAX_PIECES


def keys(records):
    """Exact mover-relative inputs for split protection and duplicate counts."""
    board = records['board'].copy()
    for start in range(0, len(records), 16384):
        part = board[start : start + 16384]
        gote = records['side'][start : start + len(part)] == 1
        rotated = part[gote, ::-1]
        part[gote] = np.where(rotated == 0, 0, np.where(rotated > 41, rotated - 41, rotated + 41))
    return board.view(np.dtype((np.void, 144))).ravel()


def from_native(sample):
    """Independently encode a profile fixture, then compare its packed Rust board."""
    original = 'P GB L RC Cu Si G FL BT DE K Ki Ph SM VM R B DH DK Ln FK'.split()
    promoted = [piece for piece in original if piece not in ('K', 'Ln', 'FK')]
    row = np.zeros(1, DTYPE)
    row['side'] = int(sample['side'] == 'gote')
    protected = sample['protection']['squares']
    for at, piece in sample['pieces']:
        if at in protected:
            if (piece['base'], piece['promoted']) not in (('Ln', False), ('Ki', True)):
                raise ValueError('protected non-Lion')
            identity = 39 if piece['base'] == 'Ln' else 40
        elif piece['promoted']:
            identity = 21 + promoted.index(piece['base'])
        else:
            identity = original.index(piece['base'])
        square = (at[1] - 1) * 12 + 12 - at[0]
        row['board'][0, square] = 1 + identity + 41 * int(piece['side'] == 'gote')
    if row['board'][0].tolist() != sample['packed']:
        raise ValueError('packed Chu feature identities differ from the native board')
    return row
