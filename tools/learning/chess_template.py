"""Chess feature maps of the generic template, written independently of the
native encoder so that the fixture checks one against the other."""
from tools.experiments.core import digest

from . import template

PROFILE = 'mshogi.chess.match.v1'
PIECE_SQUARE = 'mshogi.chess.piece-square-768.v1'
KING_MIRROR_4 = 'mshogi.chess.king4-mirror-768.v1'
ROYAL_BUCKETS = {PIECE_SQUARE: 1, KING_MIRROR_4: 4}
INPUTS = 768
MAX_PIECES = 32
KINDS = 'pnbrqk'


def make(width, feature_map=PIECE_SQUARE, **components):
    return template.Template(inputs=INPUTS, max_active=MAX_PIECES, profile=PROFILE,
                             feature_map=feature_map, width=width,
                             royal_buckets=ROYAL_BUCKETS[feature_map], **components)


def key(feature_map, perspective, king):
    """Royal bucket and file mirror of a perspective (White = 0), King square a1 = 0."""
    if feature_map == PIECE_SQUARE:
        return 0, False
    relative = king ^ (56 * perspective)
    rank = relative // 8
    return (0 if rank == 0 else 1 if rank == 1 else 2 if rank < 4 else 3), relative % 8 >= 4


def output_bucket(pieces, buckets):
    return min(max(pieces - 1, 0) * buckets // MAX_PIECES, buckets - 1)


def encode_fen(fen, feature_map, output_buckets):
    """Mover-first sorted bucketed inputs and the output bucket of a FEN."""
    board, turn = fen.split()[:2]
    pieces = []
    for r, row in enumerate(board.split('/')):
        file = 0
        for c in row:
            if c.isdigit():
                file += int(c)
                continue
            pieces.append((int(c.islower()), KINDS.index(c.lower()), (7 - r) * 8 + file))
            file += 1
    kings = {color: sq for color, kind, sq in pieces if kind == 5}
    mover = int(turn == 'b')
    inputs = []
    for perspective in (mover, 1 - mover):
        bucket, mirror = key(feature_map, perspective, kings[perspective])
        inputs.append(sorted(
            bucket * INPUTS + (6 * (color != perspective) + kind) * 64
            + (sq ^ (56 * perspective) ^ (7 * mirror))
            for color, kind, sq in pieces))
    return inputs, output_bucket(len(pieces), output_buckets)


FIXTURE_FENS = [
    '7k/8/2n5/8/8/8/1P6/K7 w - - 0 1',
    '7k/8/2n5/8/8/8/1P6/K7 b - - 0 1',
    'r3k2r/pp3ppp/8/8/8/8/PP3PPP/R3K2R w KQkq - 0 1',
    'r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP3PPP/R2QKB1R b KQ - 0 8',
    '8/5k2/3p4/2pP1p2/2P2P2/4K3/8/8 w - - 0 40',
    'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1',
    '4r1k1/1p3ppp/p7/3Q4/8/1P4P1/P4P1P/6K1 b - - 1 30',
    '8/8/8/3k4/8/8/2Q5/6K1 w - - 0 50',
]


def synthetic():
    """Small model with every component and exact known answers. Integer
    parameters come from a fixed generator, so the bytes do not depend on the
    PyTorch version."""
    state = 306

    def draw(n, low, high):
        nonlocal state
        out = []
        for _ in range(n):
            state = (state * 6364136223846793005 + 1442695040888963407) % (1 << 64)
            out.append(low + (state >> 33) % (high - low + 1))
        return out

    width, royal, out = 32, 4, 8
    shape = dict(inputs=INPUTS, width=width, activation='screlu', royal_buckets=royal,
                 output_buckets=out, bypass=True, max_active=MAX_PIECES)
    parts = dict(rows=draw(royal * INPUTS * width, -60, 60), bias=draw(width, -20, 90),
                 bypass=draw(royal * INPUTS * out, -9_000, 9_000),
                 head=draw(out * 2 * width, -150, 150), head_bias=draw(out, -900_000, 900_000))
    data = template.encode(shape, PROFILE, KING_MIRROR_4, parts)
    cases = [encode_fen(fen, KING_MIRROR_4, out) for fen in FIXTURE_FENS]
    scores = template.integer_scores(data, [(m, o, b) for (m, o), b in cases])
    vectors = {'model_sha256': digest(data), 'profile': PROFILE, 'feature_map': KING_MIRROR_4,
               'positions': [dict(fen=fen, inputs=inputs, output_bucket=bucket, score_cp=score)
                             for fen, (inputs, bucket), score in zip(FIXTURE_FENS, cases, scores,
                                                                      strict=True)]}
    return data, vectors
