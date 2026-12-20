"""Read-only Chu projections of the selected plain integer networks."""

from pathlib import Path
import json

import numpy as np

from tools.learning import chess_template as chess, chu_template as chu, shogi_template as shogi, template

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / 'docs/m4/chu/fixtures.json'
ORIGINAL = 'P GB L RC Cu Si G FL BT DE K Ki Ph SM VM R B DH DK Ln FK'.split()
PROMOTABLE = [f for f in ORIGINAL if f not in ('K', 'FK', 'Ln')]
SOURCES = {'chess': chess, 'shogi': shogi}
ORTH = {(0, -1), (0, 1), (-1, 0), (1, 0)}
DIAG = {(x, y) for x in (-1, 1) for y in (-1, 1)}
ALL = ORTH | DIAG
FWD = {(0, -1)}


def piece_map(game):
    """Match ordinary empty/occupied steps and clear rays in owner coordinates.

    Exclude compound rights, royals, and Chess pawns (different capture rule).
    Shogi Gold aliases need the original kind and promoted state to resolve.
    """
    fixtures = {f['id']: f for f in json.loads(FIXTURES.read_text())['fixtures']}
    faces = (
        ORIGINAL
        + [fixtures['CHU-PROMOTE-' + p + '-YES']['expected']['movement_face'] for p in PROMOTABLE]
        + ['Ln', 'Ln']
    )
    donor = {'b': (set(), DIAG), 'r': (set(), ORTH)}
    if game == 'chess':
        donor['q'] = (set(), ALL)
        names = chess.KINDS
    else:
        donor.update(
            {
                '+r': (DIAG, ORTH),
                '+b': (ORTH, DIAG),
                'l': (set(), FWD),
                'p': (FWD, set()),
                's': (FWD | DIAG, set()),
                'g': (ALL - {(-1, 1), (1, 1)}, set()),
            }
        )
        names = shogi.FACES
    mapped = {}
    groups = {}
    for i, face in enumerate(faces):
        if face in ('K', 'Pr', 'SE', 'HF', 'Ln'):
            continue
        signature = fixtures['CHU-MOVE-' + face]['expected']
        if signature['jump_offsets']:
            continue
        steps, rays = (set(map(tuple, signature[k])) for k in ('step_offsets', 'ray_directions'))
        # Some fixtures omit one-step offsets already covered by a ray.
        matches = [p for p, (s, r) in donor.items() if (steps - rays, rays) == (s - r, r)]
        if matches:
            (p,) = matches
            if p == 'g' and i >= 21:
                if PROMOTABLE[i - 21] != 'P':
                    continue
                p = '+p'
            mapped[i] = names.index(p)
            groups[i] = 'mixed' if steps - rays and rays else 'rays' if rays else 'step'
    return mapped, groups


def squares(game, nearest=False, reflect=False):
    n = 8 if game == 'chess' else 9
    y, x = np.indices((12, 12)).reshape(2, -1)
    if reflect:
        x = 11 - x
    if game == 'chess':
        y = 11 - y
    x, y = x * (n - 1) / 11, y * (n - 1) / 11
    if nearest:
        return [(np.rint(y).astype(int) * n + np.rint(x).astype(int), np.ones(144))]
    a, b = np.floor(x).astype(int), np.floor(y).astype(int)
    return [
        (
            np.minimum(b + j, n - 1) * n + np.minimum(a + i, n - 1),
            (x - a if i else 1 - x + a) * (y - b if j else 1 - y + b),
        )
        for i in range(2)
        for j in range(2)
    ]


def half_away(a):
    return (np.sign(a) * np.floor(np.abs(a) + 0.5)).astype(np.int32)


def project(raw, game, control='mapped', nearest=False, reflect=False, common=False):
    shape, profile, feature, p = template.decode(raw)
    src = SOURCES[game]
    if (profile, feature, shape) != (src.PROFILE, src.PIECE_SQUARE, src.make(64).shape()):
        raise ValueError('incorrect donor identity or shape')
    mapped, groups = piece_map(game)
    if common:
        both = piece_map('chess')[0].keys() & piece_map('shogi')[0].keys()
        mapped = {k: v for k, v in mapped.items() if k in both}
    lut = np.zeros((2, 41, 144, 64), np.float64)
    coords = squares(game, nearest, reflect)
    faces = 6 if game == 'chess' else 14
    n = 8 if game == 'chess' else 9
    table = p['rows'][: 2 * faces * n * n * 64].reshape(2, faces, n * n, 64)
    for k, face in mapped.items():
        for indices, w in coords:
            lut[:, k] += table[:, face, indices] * w[:, None]
    rng = np.random.default_rng(29202)
    if control == 'piece':
        for role in sorted(set(groups.values())):
            ids = sorted(k for k in mapped if groups[k] == role)
            if not ids:
                continue
            # Rotate sorted donor-face blocks to maximize changed assignments.
            ids.sort(key=mapped.get)
            shifts = [np.roll(ids, j) for j in range(len(ids))]
            perm = max(shifts, key=lambda a: sum(mapped[k] != mapped[v] for k, v in zip(ids, a)))
            lut[:, ids] = lut[:, perm].copy()
            for k, v in zip(ids, perm, strict=True):
                if mapped[k] == mapped[v]:
                    lut[:, k] = lut[:, k, rng.permutation(144)].copy()
    elif control == 'spatial':
        lut = lut[:, :, rng.permutation(144)]
    elif control == 'random':
        # Independent random readout with the same per-perspective mean and spread.
        head = p['head'].reshape(2, 64)
        draws = rng.normal(size=head.shape)
        draws = (draws - draws.mean(1)[:, None]) / draws.std(1)[:, None]
        p['head'] = half_away(draws * head.std(1)[:, None] + head.mean(1)[:, None]).ravel()
    elif control != 'mapped':
        raise ValueError(control)
    floating = lut.reshape(-1, 64)
    rows = half_away(floating)
    target = dict(shape, inputs=chu.INPUTS, max_active=chu.MAX_PIECES)
    parts = dict(p, rows=rows)
    # Loader's actual bound and trainer's stricter uniform parameter constraint differ.
    return target, parts, floating, mapped


def widening(raw, cases):
    shape, profile, feature, parts = template.decode(raw)
    w = shape['width']
    copies = 1024 // w
    head = parts['head'].reshape(2, w, 1)
    q, rem = np.divmod(head, copies)
    wide = dict(
        parts,
        rows=np.repeat(parts['rows'].reshape(-1, w), copies, axis=1),
        bias=np.repeat(parts['bias'], copies),
        head=q + (np.arange(copies) < rem),
    )
    data = template.encode(dict(shape, width=w * copies), profile, feature, wide)
    expected = template.integer_scores(raw, cases)
    if expected != template.integer_scores(data, cases):
        raise ValueError('widening changed a score')
    return expected


def fixture_checks():
    setup = json.loads(FIXTURES.read_text())['fixtures'][0]['expected']['board']
    row = np.zeros(1, chu.DTYPE)
    for item in setup:
        x, y = item['at']
        row['board'][0, (y - 1) * 12 + 12 - x] = (
            1 + ORIGINAL.index(item['piece']) + 41 * (item['side'] == 'gote')
        )
    assert np.count_nonzero(row['board']) == 92
    assert len(piece_map('chess')[0]) == 6
    for game, expected in [('chess', 10), ('shogi', 52)]:
        mapping = piece_map(game)[0]
        codes = row['board'][0].astype(int) - 1
        assert np.isin(codes[codes >= 0] % 41, list(mapping)).sum() == expected
        coords = squares(game)
        n = 8 if game == 'chess' else 9
        at = sum(ix * wt for ix, wt in coords)
        assert tuple(at[[0, 11, 132, 143]]) == ((56, 63, 0, 7) if n == 8 else (0, 8, 72, 80))
    row['board'][0, 0] = 0  # asymmetric corner
    rotated = row.copy()
    b = row['board'][:, ::-1].astype(int)
    rotated['board'] = np.where(b == 0, 0, np.where(b > 41, b - 41, b + 41))
    rotated['side'] = 1
    enc = [chu.inputs(x, chu.PIECE_SQUARE, 1)[0][0] for x in (row, rotated)]
    assert np.array_equal(np.sort(enc[0]), np.sort(enc[1]))
    cases = [
        (a, b, k) for (a, b), k in [chess.encode_fen(f, chess.PIECE_SQUARE, 1) for f in chess.FIXTURE_FENS]
    ]
    out = {}
    for path in sorted((ROOT / 'desktop/src-tauri/models').glob('*.nnue')):
        raw = path.read_bytes()
        scores = widening(raw, cases)
        shape, base, _, _ = project(raw, 'chess')
        bound = np.sort(np.abs(base['rows']), axis=0)[-92:].sum(0) + np.abs(base['bias'])
        if bound.max() <= template.I16:
            template.encode(shape, chu.PROFILE, chu.PIECE_SQUARE, base)
        for control in ('piece', 'spatial', 'random'):
            wrong = project(raw, 'chess', control)[1]
            assert any(np.any(wrong[k] != base[k]) for k in ('rows', 'head'))
        for indices in enc:
            sample = [(a[a < chu.INPUTS].tolist(), b[b < chu.INPUTS].tolist(), 0) for a, b in [indices]]
            a, b, _ = sample[0]
            lanes = np.clip([base['rows'][v].sum(0) + base['bias'] for v in (a, b)], 0, 127)
            score = int(half_away((lanes.ravel() @ base['head'] + base['head_bias'][0]) / 8128))
            if indices is enc[0]:
                first = score
            else:
                assert first == score
        out[path.stem] = dict(widening=scores, asymmetric_chu=score, accumulator_bound=int(bound.max()))
    return out


if __name__ == '__main__':
    print(json.dumps(fixture_checks()))
