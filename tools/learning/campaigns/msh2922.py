"""Zero-fit Chu archive probe. Pass a local mirror of the immutable input keys."""

import argparse
import gzip
import json
from pathlib import Path
from collections import defaultdict

import numpy as np

from tools.experiments.core import digest
from tools.learning import chu_template as chu, fit, shards, shogi_template, template
from . import msh2922_mapping as mapping
from .msh1355_training import cap_per_family, SLOPE

PILOT = 'learning/chu/mshogi.chu.jcsa2019.v1/sources/pilot-1352-v1'
STUDY = 'learning/chu/mshogi.chu.jcsa2019.v1/sources/diagnosis-1355-v1'
RANK = 'learning/chu/mshogi.chu.jcsa2019.v1/sources/ranking-1357-v1'
SHOGI = 'learning/shogi/mshogi.shogi.csa36.v1/sources/pilot-1351-v1/fits/a0-2000000'
CHESS_ID = '0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49'
SHOGI_ID = '8eb6f181dda17fe61e9e7172cc9ef6287049c489e4d7372106a342746887cde7'
CHU_ID = '0f1000646d0f68b97b644c5c6f9a8aa52441f222b2e0f00548e981cc1c4291e8'


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()) if path.suffix == '.gz' else path.read_bytes())


def checked(path, expected):
    value = path.read_bytes()
    if digest(value) != expected:
        raise ValueError(f'wrong input identity {path}')
    return value


def packed(items):
    rows = np.zeros(len(items), chu.DTYPE)
    for k in ('board', 'side'):
        rows[k] = [r[k] for r in items]
    return rows


def corpus(root):
    source = root / PILOT

    def load(role):
        key = 'shards' if role == 'full' else 'validation_shards'
        ref = read(source / 'fits/full/fit.json')[key]
        manifest = json.loads(checked(source / ref['key'], ref['sha256']))
        paths = []
        for part in manifest['parts']:
            path = source / part['key']
            checked(path, part['sha256'])
            paths.append(path)
        return shards.dataset(paths)[1]

    full, valid = load('full'), load('validation')
    held = fit.held_out(full['line'], 16)
    protect = set(x.tobytes() for x in chu.keys(np.concatenate([full[held], valid])))
    pool = full[~held]
    pool = pool[[k.tobytes() not in protect for k in chu.keys(pool)]]
    fam = np.random.default_rng(1355001).permutation(np.unique(pool['line']))[:64]
    train = cap_per_family(pool[np.isin(pool['line'], fam)], 64)
    if (len(pool), len(valid), len(np.unique(valid['line']))) != (678474, 7809, 32):
        raise ValueError('archived fold changed')
    return train, valid, set(k.tobytes() for k in chu.keys(pool))


def banks(root, seen):
    """Use every eligible child as in MSH-135.7. Retain the native reply metadata."""
    all_roots = read(root / STUDY / 'controls/panels/confirmation.json.gz')['roots']
    bank = []
    exclusions = dict(total=0, overlap=0, terminal=0, depth_or_mate=0)
    for r in all_roots:
        items = r['info']['children']
        rows = packed(items)
        keep = []
        for i, (k, c) in enumerate(zip(chu.keys(rows), items, strict=True)):
            exclusions['total'] += 1
            if k.tobytes() in seen:
                exclusions['overlap'] += 1
            elif c['outcome'] is not None:
                exclusions['terminal'] += 1
            elif c['child_depth'] != 3 or c['mover_cp3'] is None or abs(c['mover_cp3']) >= 999744:
                exclusions['depth_or_mate'] += 1
            else:
                keep.append(i)
        children = [items[i] for i in keep]
        bank.append(
            dict(
                family=r['family'],
                phase=r['phase'],
                ply=r['ply'],
                rows=rows[keep],
                parent=r['info']['board'],
                children=children,
                recorded=r['recorded'],
                truth=np.array([c['mover_cp3'] for c in children]),
                role='confirmation',
            )
        )
    matched = read(root / RANK / 'data/matched-pairs.json.gz')
    played = []
    for r in matched['pairs']:
        if r['role'] != 'held' or r['labels'][1] is None:
            continue
        rows = packed(r['rows'])
        if any(k.tobytes() in seen for k in chu.keys(rows)):
            raise ValueError('held fork repeats pretraining')
        for k, item in enumerate(r['rows']):
            rows['score'][k] = item['original_cp']
            rows['result'][k] = item['result']
            rows['line'][k] = r['family']
        played.append(rows)
        bank.append(
            dict(
                family=r['family'],
                phase='fork',
                role='fork',
                ply=r['ply'],
                rows=rows,
                children=None,
                truth=-np.array(r['labels'][1]['child_cp']),
            )
        )
    return bank, np.concatenate(played), dict(confirmation=exclusions, forks=matched['counts'])


def forward(parts, rows, floating=None):
    """Wide sums, native sign/rounding and caller-selected table precision."""
    width = len(parts['bias'])
    table = parts['rows'].reshape(-1, width) if floating is None else floating
    table = np.vstack((table, np.zeros((1, width), dtype=table.dtype)))
    output, hidden = [], []
    for start in range(0, len(rows), 64):
        x, _ = chu.inputs(rows[start : start + 64], chu.PIECE_SQUARE, 1)
        pre = table[x].sum(2) + parts['bias']
        lanes = pre.clip(0, 127).reshape(len(x), 2 * width)
        z = (lanes @ parts['head'] + parts['head_bias'][0]) / 8128
        output.append(np.clip(mapping.half_away(z) if floating is None else z, -20000, 20000))
        if width == 64:
            hidden.append(pre)
    return np.concatenate(output), np.concatenate(hidden) if hidden else None


def density(rows):
    return np.count_nonzero(rows['board'], axis=1)


def distribution(x):
    return np.quantile(x, [0, 0.05, 0.5, 0.95, 1]).tolist() if len(x) else []


def activity(pre):
    values = pre.reshape(-1, pre.shape[-1])
    clipped = values.clip(0, 127)
    cov = np.cov(clipped.T)
    lam = np.maximum(0, np.linalg.eigvalsh(cov))
    return dict(
        pre=distribution(values.ravel()),
        low=float((values <= 0).mean()),
        high=float((values >= 127).mean()),
        post=distribution(clipped.ravel()),
        variable=int((np.ptp(clipped, axis=0) > 0).sum()),
        interior=int(((values > 0) & (values < 127)).any(0).sum()),
        effective_rank=float(lam.sum() ** 2 / (lam @ lam)) if lam.any() else 0,
    )


def absolute(scores, rows, slope):
    points = rows['result'].astype(float) / 2
    cp = rows['score'].astype(float)
    p = 1 / (1 + np.exp(-scores * slope))

    def stats(i):
        if not i.any():
            return {}
        loss = (p[i] - points[i]) ** 2
        f = rows['line'][i]
        family = {int(k): float(loss[f == k].mean()) for k in np.unique(f)}
        return dict(
            n=int(i.sum()),
            families=len(family),
            mean_prediction=float(p[i].mean()),
            points=float(points[i].mean()),
            brier=float(loss.mean()),
            family_brier=family,
            points_mae=float(np.abs(p[i] - points[i]).mean()),
            raw_cp_mae=float(np.abs(scores[i] - cp[i]).mean()),
            aligned_cp_mae=float(np.abs(scores[i] * slope / SLOPE - cp[i]).mean()),
            win_pred=float(p[i & (points == 1)].mean()) if (i & (points == 1)).any() else None,
            loss_pred=float(p[i & (points == 0)].mean()) if (i & (points == 0)).any() else None,
        )

    occ = density(rows)
    bands = np.minimum(9, (p * 10).astype(int))
    return dict(
        overall=stats(np.ones(len(rows), bool)),
        balanced=stats(np.abs(cp) <= 200),
        by_density={
            k: stats(i)
            for k, i in [('le40', occ <= 40), ('41-70', (occ > 40) & (occ <= 70)), ('gt70', occ > 70)]
        },
        reliability=[
            dict(
                bin=int(b),
                n=int((bands == b).sum()),
                forecast=float(p[bands == b].mean()),
                points=float(points[bands == b].mean()),
            )
            for b in np.unique(bands)
        ],
    )


def mapped_keys(rows, mapped, game, nearest):
    # Sparse multiset of donor row coordinates. Keep repeats, aliases and relative owners.
    board = rows['board']
    lut = np.zeros(83, int)
    for k, v in mapped.items():
        lut[[k + 1, k + 42]] = [v + 1, v + 42]
    ids = lut[board]
    if not nearest:
        return [r.tobytes() for r in ids.astype('u1')]
    coords = mapping.squares(game, True)[0][0]
    return [np.sort(r[r > 0] * 100 + coords[r > 0]).tobytes() for r in ids]


def table_classes(table, rows):
    """Integer weight-vector multiset, including aliases, in each mover-relative view."""
    _, ids = np.unique(table, axis=0, return_inverse=True)
    inactive = np.all(table == 0, axis=1)
    ids = np.append(np.where(inactive, 0, ids + 1), 0)
    inputs, _ = chu.inputs(rows, chu.PIECE_SQUARE, 1)
    keys = np.sort(ids[inputs], axis=2).reshape(len(rows), -1)
    return np.unique(keys, axis=0, return_inverse=True)[1]


def selector(root, scores, frozen):
    """Exploratory eight-alternative audit. The played anchor supplies no sibling outcome."""
    played = next((i for i, c in enumerate(root['children']) if c['action'] == root['recorded']), None)
    if played is None:
        return None
    other = np.delete(np.arange(len(scores)), played)
    rng = np.random.default_rng([29202, root['family'], root['ply']])
    picks = np.r_[played, rng.choice(other, min(8, len(other)), replace=False)]

    def ranks(v):
        return ((v[:, None] > v).sum(1) + 0.5 * (v[:, None] == v).sum(1)) / len(v)

    # Both vectors are next-mover scores. Reversing both ranks leaves disagreement unchanged.
    w = np.abs(ranks(scores[picks]) - ranks(frozen[picks]))[1:]
    n = len(w)
    uniform = np.full(n, 1 / n)
    q = uniform if not w.any() or np.ptp(scores[picks]) == 0 else 0.5 * (uniform + w / w.sum())
    consequential = np.abs(root['truth'][picks[1:]] - root['truth'][played]) >= 100
    return dict(
        n=n,
        nonuniform=not np.allclose(q, uniform),
        consequential=float(q @ consequential),
        uniform=float(uniform @ consequential),
    )


def ranking(root, scores, fp, pre, mapped, game, nearest, actual, primary):
    rows, truth = root['rows'], root['truth']
    i, j = np.triu_indices(len(rows), 1)
    d, p = truth[i] - truth[j], scores[j] - scores[i]
    floatgap = fp[j] - fp[i]
    codes = mapped_keys(rows, mapped, game, nearest)
    unique = {k: n for n, k in enumerate(dict.fromkeys(codes))}
    key = np.array([unique[k] for k in codes])
    covered = key[i] != key[j]
    if pre is not None:
        lanes = pre.clip(0, 127).reshape(len(rows), -1)
        _, klass = np.unique(lanes, axis=0, return_inverse=True)
        changed = klass[i] != klass[j]
    else:
        changed = p != 0

    def count(m):
        return dict(
            n=int(m.sum()),
            judge_ties=int((m & (d == 0)).sum()),
            preferred=int((m & (p != 0)).sum()),
            hidden_change=int((m & changed).sum()),
            right=int((m & (p * d > 0)).sum()),
            wrong=int((m & (p * d < 0)).sum()),
            tied=int((m & (p == 0) & (d != 0)).sum()),
            rounded_ties=int((m & (p == 0) & (np.abs(floatgap) > 1e-8)).sum()),
            reversed=int((m & (p * floatgap < -1e-8)).sum()),
        )

    groups = dict(
        all=np.ones(len(d), bool),
        mapped=covered,
        unmapped=~covered,
        distinguished=p != 0,
        balanced=(np.abs(truth[i]) <= 200) & (np.abs(truth[j]) <= 200),
        consequential=np.abs(d) >= 100,
    )
    if actual is not None:
        real = actual[i] != actual[j]
        groups.update(
            actual_mapped=real,
            actual_split=real & ~covered,
            actual_merge=~real & covered,
            primary_distinguished=primary[i] != primary[j],
        )
        if (changed & ~real).any():
            raise ValueError('unchanged feature multiset changed hidden lanes')
    children = root['children']
    if children is not None:
        parent = np.array(root['parent'])
        origin = np.array([(a['action']['from'][1] - 1) * 12 + 12 - a['action']['from'][0] for a in children])
        unfamiliar = ~np.isin((parent[origin] - 1) % 41, list(mapped))
        reply = np.array([a['double_capture_replies'] > 0 or a['reply_royal_threat'] for a in children])
        special = np.array([len(a['action']['route']) == 2 or a['action']['promote'] for a in children])
        mobility = np.array([a['reply_mobility'] for a in children])
        groups.update(
            unfamiliar=unfamiliar[i] | unfamiliar[j],
            compound_or_promotion=special[i] | special[j],
            different_reply_danger=reply[i] != reply[j],
            different_reply_count=mobility[i] != mobility[j],
        )
    n_best = scores == scores.min() if len(scores) else np.array([], bool)
    return dict(
        family=root['family'],
        phase=root['phase'],
        role=root['role'],
        ply=root['ply'],
        choices=len(rows),
        best_tied=int(n_best.sum()),
        unique_values=len(set(scores)),
        regret_cp=float(truth.max() - truth[n_best].mean()) if len(truth) else None,
        groups={k: count(m) for k, m in groups.items()},
    )


def bounds(parts):
    table = parts['rows'].reshape(-1, len(parts['bias']))
    a = np.partition(np.abs(table), -92, axis=0)[-92:].sum(0) + np.abs(parts['bias'])
    h = np.abs(parts['head'].reshape(2, -1)).sum(1) * 127
    return dict(
        accumulator=int(a.max()),
        head=int(h.max()),
        row_max=int(np.abs(table).max()),
        outside_trainer=int((np.abs(table) > 254).sum()),
        native_safe=bool(a.max() <= template.I16 and h.max() <= template.I32),
    )


def run(root):
    train, valid, seen = corpus(root)
    bank, played, census = banks(root, seen)
    all_rows = np.concatenate([train, valid, played] + [r['rows'] for r in bank])
    ends = np.cumsum([len(train), len(valid), len(played)] + [len(r['rows']) for r in bank])
    archives = dict(
        chess=checked(mapping.ROOT / 'desktop/src-tauri/models' / (CHESS_ID + '.nnue'), CHESS_ID),
        shogi=checked(root / SHOGI / ('epoch-032-' + SHOGI_ID + '.nnue'), SHOGI_ID),
        chu=checked(root / STUDY / 'models' / (CHU_ID + '.nnue'), CHU_ID),
    )
    out = dict(
        census=census,
        training=dict(rows=len(train), families=sorted(map(int, set(train['line'])))),
        fixtures=mapping.fixture_checks(),
        variants={},
    )
    # Widen the retrieved Shogi source, including positions with nonempty hands and both turns.
    x, b = shogi_template.inputs(
        np.concatenate([shogi_template.from_sfen(f) for f in shogi_template.FIXTURES]),
        shogi_template.PIECE_SQUARE,
        1,
    )
    out['shogi_widening'] = mapping.widening(
        archives['shogi'], [(a[a < 2344], o[o < 2344], int(k)) for (a, o), k in zip(x, b, strict=True)]
    )
    rng = np.random.default_rng(29203)
    target = dict(
        rows=mapping.half_away(rng.uniform(-0.05, 0.05, (chu.INPUTS, 64)) * 127),
        bias=np.zeros(64),
        head=np.zeros(128),
        head_bias=[0],
    )
    _, reference = forward(target, train)
    reference = reference.reshape(-1, 64)
    parents = packed(
        [
            dict(board=r['parent'], side=1 - int(r['rows']['side'][0]))
            for r in bank
            if r['children'] is not None
        ]
    )
    for game in ('chu', 'constant', 'chess', 'shogi'):
        native = game in ('chu', 'constant')
        slope = SLOPE if native else fit.LOG_ODDS_PER_CP
        seen_rows = None
        correct_donor = False
        variants = (
            ['base']
            if native
            else [
                'mapped',
                'piece',
                'spatial',
                'random',
                'nearest',
                'reflection',
                'common',
                'adjusted-mapped',
                'adjusted-piece',
                'adjusted-spatial',
                'adjusted-random',
            ]
        )
        for variant in variants:
            corrected = variant.startswith('adjusted-')
            nearest = variant == 'nearest'
            if native:
                mapped = {k: k for k in range(41)}
                if game == 'chu':
                    shape, profile, feature, parts = template.decode(archives[game])
                    if (profile, feature, shape['width']) != (chu.PROFILE, chu.PIECE_SQUARE, 1024):
                        raise ValueError('incorrect Chu control')
                    parts['rows'] = parts['rows'].astype(np.int32)
                    scores, pre = forward(parts, all_rows)
                else:
                    scores = np.zeros(len(all_rows), dtype=int)
                    pre = None
                if game == 'chu':
                    frozen = scores
                fp = scores
                report = {}
            else:
                base = variant.removeprefix('adjusted-')
                control = base if base in ('piece', 'spatial', 'random') else 'mapped'
                shape, parts, table, mapped = mapping.project(
                    archives[game], game, control, nearest, variant == 'reflection', variant == 'common'
                )
                if corrected:
                    if not correct_donor:
                        continue
                    # An optional fold-only correction when the raw map fails the export bound
                    # never choose the intervention using held predictions or labels.
                    _, sample = forward(parts, train, table)
                    sample = sample.reshape(-1, 64)
                    mean, std = sample.mean(0), sample.std(0)
                    if (std == 0).any():
                        raise ValueError('degenerate lane needs random reinitialization')
                    ratio = reference.std(0) / std
                    table = table * ratio
                    parts['bias'] = mapping.half_away((parts['bias'] - mean) * ratio + reference.mean(0))
                    parts['rows'] = mapping.half_away(table)
                safety = bounds(parts)
                if safety['native_safe']:
                    template.encode(shape, chu.PROFILE, chu.PIECE_SQUARE, parts)
                scores, pre = forward(parts, all_rows)
                fp, _ = forward(parts, all_rows, table)
                report = dict(safety=safety, mapping=mapped, trained_on_inputs=len(train) if corrected else 0)
                if variant in ('mapped', 'adjusted-mapped'):
                    primary = scores
                if variant == 'mapped':
                    correct_donor = not safety['native_safe']
                    seen_rows = parts['rows'].copy()
                report['changed_rows'] = int(np.any(parts['rows'] != seen_rows, axis=1).sum())
                occupied = density(train)
                codes = train['board'].astype(int) - 1
                count = np.sum((codes >= 0) & np.isin(codes % 41, list(mapped)), axis=1)
                report['mapped_pieces'] = distribution(count)
                report['hidden'] = {
                    name: activity(pre[: len(train)][mask])
                    for name, mask in [
                        ('all', occupied > 0),
                        ('le40', occupied <= 40),
                        ('41-70', (occupied > 40) & (occupied <= 70)),
                        ('gt70', occupied > 70),
                        ('sente', train['side'] == 0),
                        ('gote', train['side'] == 1),
                    ]
                    if mask.any()
                }
            report['validation'] = absolute(scores[ends[0] : ends[1]], valid, slope)
            report['played_forks'] = absolute(scores[ends[1] : ends[2]], played, slope)
            report['roots'] = []
            parent_pre = None
            actual = None
            if not native:
                _, parent_pre = forward(parts, parents)
                actual = table_classes(parts['rows'], all_rows[ends[2] :])
            for n, r in enumerate(bank):
                sl = slice(ends[n + 2], ends[n + 3])
                report['roots'].append(
                    ranking(
                        r,
                        scores[sl],
                        fp[sl],
                        pre[sl] if pre is not None else None,
                        mapped,
                        game,
                        nearest,
                        actual[sl.start - ends[2] : sl.stop - ends[2]] if actual is not None else None,
                        primary[sl] if not native else None,
                    )
                )
                if r['children'] is not None:
                    report['roots'][-1]['selector'] = selector(r, scores[sl], frozen[sl])
                if parent_pre is not None and r['children'] is not None:
                    # Child slot 1 is the parent's original mover.
                    ps = parent_pre[n, ::-1]
                    move = np.any(pre[sl] != ps, axis=(1, 2))
                    post = np.any(pre[sl].clip(0, 127) != ps.clip(0, 127), axis=(1, 2))
                    pk = mapped_keys(parents[n : n + 1], mapped, game, nearest)[0]
                    changes = np.array([ck != pk for ck in mapped_keys(r['rows'], mapped, game, nearest)])
                    report['roots'][-1]['moves'] = dict(
                        n=len(post),
                        covered=int(changes.sum()),
                        pre_changed=int(move.sum()),
                        post_changed=int(post.sum()),
                        changed_lanes=distribution(
                            np.sum(pre[sl].clip(0, 127) != ps.clip(0, 127), axis=(1, 2))
                        ),
                    )
            out['variants'][game + '-' + variant] = report
    out['contrasts'] = contrasts(out['variants'])
    return out


def families(report, role):
    if role in ('validation', 'played_forks'):
        return report[role]['overall']['family_brier']
    values = defaultdict(list)
    for r in report['roots']:
        if r['role'] != role:
            continue
        c = r['groups']['all']
        judged = c['n'] - c['judge_ties']
        if judged:
            values[r['family']].append((c['right'] + 0.5 * c['tied']) / judged)
    return {f: np.mean(v) for f, v in values.items()}


def contrasts(variants):
    result = {}
    for donor in ('shogi', 'chess', 'chess-adjusted'):
        a = variants[donor + '-mapped']
        for control in [donor + '-' + k for k in ('piece', 'spatial', 'random')] + [
            'constant-base',
            'chu-base',
        ]:
            roles = {}
            for role in ('confirmation', 'fork', 'validation', 'played_forks'):
                left, right = families(a, role), families(variants[control], role)
                delta = np.array([left[f] - right[f] for f in left])
                rng = np.random.default_rng(29202)
                draws = rng.choice(delta, size=(10000, len(delta))).mean(1)
                roles[role] = dict(
                    n=len(delta),
                    mean=float(delta.mean()),
                    interval=np.quantile(draws, [0.025, 0.975]).tolist(),
                )
            result[donor + ' vs ' + control] = roles
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mirror', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_bytes(gzip.compress(json.dumps(run(args.mirror), allow_nan=False).encode(), mtime=0))
