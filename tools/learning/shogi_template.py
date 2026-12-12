"""Standard Shogi board faces and hand counts for the shared sparse network."""
import numpy as np

from . import template

PROFILE = 'mshogi.shogi.csa36.v1'
PIECE_SQUARE = 'mshogi.shogi.board-hand-2344.v1'
ROYAL_BUCKETS = {PIECE_SQUARE: 1}
INPUTS = 2344
MAX_PIECES = 40
PACKING = 'mshogi.shogi.board-hand-109.v1'
DTYPE = np.dtype([('board', 'u1', 81), ('hands', 'u1', (2, 7)), ('side', 'u1'),
                  ('result', 'u1'), ('score', '<i2'), ('ply', '<u2'),
                  ('line', '<u4'), ('game', '<u4')])
FACES = ('k', 'r', 'b', 'g', 's', 'n', 'l', 'p', '+r', '+b', '+s', '+n', '+l', '+p')
HAND = 'rbgsnlp'
OFFSETS = np.array([0, 2, 4, 8, 12, 16, 20])
FIXTURES = ('lnsgkgsnl/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL b - 1',
            '4k4/3p5/4+P4/9/9/9/4p4/9/4K4 b 2P2n 1',
            '4k4/9/3+B5/9/9/9/5+r3/9/4K4 w S 1',
            '4k4/9/9/9/9/9/9/9/4K4 w 18P2r 1')


def make(width, feature_map=PIECE_SQUARE, **components):
    return template.Template(inputs=INPUTS, max_active=MAX_PIECES, profile=PROFILE,
                             feature_map=feature_map, width=width,
                             royal_buckets=ROYAL_BUCKETS[feature_map], **components)


def from_sfen(sfen):
    board, turn, hands, _ = sfen.split()
    row = np.zeros(1, DTYPE)
    row['side'] = int(turn == 'w')
    square, promoted = 0, ''
    for char in board.replace('/', ''):
        if char.isdigit():
            square += int(char)
        elif char == '+':
            promoted = '+'
        else:
            row['board'][0, square] = 1 + 14 * char.islower() + FACES.index(promoted + char.lower())
            square += 1
            promoted = ''
    count = ''
    for char in hands:
        if char.isdigit():
            count += char
        elif char != '-':
            row['hands'][0, int(char.islower()), HAND.index(char.lower())] = int(count or '1')
            count = ''
    return row


def inputs(records, feature_map, output_buckets):
    """Mover-first perspectives, with one active row per nonempty hand kind."""
    if feature_map != PIECE_SQUARE:
        raise ValueError('unsupported Shogi feature map')
    n = len(records)
    out = np.full((n, 2, MAX_PIECES), INPUTS, dtype=np.int64)
    rows, squares = np.nonzero(records['board'])
    codes = records['board'][rows, squares].astype(np.int64) - 1
    counts = np.bincount(rows, minlength=n)
    offsets = np.cumsum(counts) - counts
    columns = np.arange(len(rows)) - offsets[rows]
    hr, owners, kinds = np.nonzero(records['hands'])
    hand_counts = records['hands'][hr, owners, kinds].astype(np.int64)
    hand_rows = np.bincount(hr, minlength=n)
    hand_columns = np.arange(len(hr)) - (np.cumsum(hand_rows) - hand_rows)[hr] + counts[hr]
    for slot in (0, 1):
        p = records['side'] ^ slot
        relative = np.where(p[rows], 80 - squares, squares)
        out[rows, slot, columns] = ((codes // 14 != p[rows]) * 14 + codes % 14) * 81 + relative
        out[hr, slot, hand_columns] = 2268 + (owners ^ p[hr]) * 38 + OFFSETS[kinds] + hand_counts - 1
    promoted = np.bincount(rows[codes % 14 >= 8], minlength=n)
    phase = records['hands'].sum(axis=(1, 2), dtype=np.int64) + promoted
    return out, np.minimum(phase, 7) * output_buckets // 8


def keys(records):
    """Exact mover-relative board and hand identities, including rotated transpositions."""
    key = np.empty((len(records), 95), dtype=np.uint8)
    key[:, :81] = records['board']
    key[:, 81:] = records['hands'].reshape(-1, 14)
    for start in range(0, len(records), 16384):
        part = records[start:start + 16384]
        gote = part['side'] == 1
        board = part['board'][gote, ::-1]
        dest = key[start:start + len(part)]
        dest[gote, :81] = np.where(board == 0, 0, np.where(board > 14, board - 14, board + 14))
        dest[gote, 81:] = part['hands'][gote, ::-1].reshape(-1, 14)
    return key.view(np.dtype((np.void, 95))).ravel()
