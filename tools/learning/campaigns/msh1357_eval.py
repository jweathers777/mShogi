"""Offline family-level measurements on frozen native exports."""

import numpy as np

from tools.experiments import gcp
from tools.learning import chu_template as chu, template
from tools.learning.campaign import objects
from . import msh1355_panels as panels, msh1355_training as training, msh1357_pairs as pairs


def integer(raw, rows):
    x, b = chu.inputs(rows, chu.PIECE_SQUARE, 1)
    cases = [
        (a[a < chu.INPUTS].tolist(), c[c < chu.INPUTS].tolist(), int(k))
        for (a, c), k in zip(x, b, strict=True)
    ]
    return np.array(template.integer_scores(raw, cases))


def paired(truth, pred):
    truth, pred = np.asarray(truth), np.asarray(pred)
    take = truth != 0
    return dict(
        n=int(take.sum()),
        judge_ties=int((~take).sum()),
        right=int(((truth * pred > 0) & take).sum()),
        ties=int(((pred == 0) & take).sum()),
        wrong=int((pred * truth < 0).sum()),
        material=int((np.abs(truth) >= 100).sum()),
        material_wrong=int(((np.abs(truth) >= 100) & (truth * pred < 0)).sum()),
    )


def bank(path, raw, roots, pretrained):
    # All legal sibling combinations at the archived common child depth, one vote per root in analysis.
    values = []
    positions = []
    for root in roots:
        children = root['info']['children']
        rows = np.zeros(len(children), chu.DTYPE)
        rows['board'] = [c['board'] for c in children]
        rows['side'] = [c['side'] for c in children]
        positions.append(rows)
    predictions = -integer(raw, np.concatenate(positions))
    offset = 0
    for root, rows in zip(roots, positions, strict=True):
        children = root['info']['children']
        selected = [
            i
            for i, (c, k) in enumerate(zip(children, pairs.inputs(rows), strict=True))
            if k not in pretrained
            and c['outcome'] is None
            and c['mover_cp3'] is not None
            and c['child_depth'] == 3
            and abs(c['mover_cp3']) < 999744
        ]
        model = predictions[offset : offset + len(rows)][selected]
        teacher = np.array([children[i]['mover_cp3'] for i in selected], dtype=int)
        offset += len(rows)
        i, j = np.triu_indices(len(selected), k=1)
        d = teacher[i] - teacher[j]
        p = model[i] - model[j]
        balanced = (np.abs(teacher[i]) <= 200) & (np.abs(teacher[j]) <= 200)
        values.append(
            dict(
                family=root['family'],
                phase=root['phase'],
                legal=len(children),
                judged=len(selected),
                ordering=paired(d, p),
                balanced=paired(d[balanced], p[balanced]),
            )
        )
    moves = panels.panel_scores(path, roots, {}, repeats=3)
    for result in moves['observations']:
        index = next(
            i for i, r in enumerate(roots) if (r['family'], r['phase']) == (result['family'], result['phase'])
        )
        root = roots[index]
        protected = pairs.inputs(positions[index])
        action = result['run']['pv'][0]
        result['pretraining_child_overlap'] = any(
            k in pretrained
            for c, k in zip(root['info']['children'], protected, strict=True)
            if c['action'] in (root['reference'], action)
        )
    return dict(roots=values, moves=moves)


def held_pairs(raw, examples):
    from .msh1357_fit import packed

    rows = [p for p in examples if p['role'] == 'held' and p['labels'][1] is not None]
    if not rows:
        return []
    pred = integer(raw, packed(rows)).reshape(-1, 2)
    out = []
    for p, s in zip(rows, pred, strict=True):
        target = p['labels'][1]['child_cp']
        # Positive difference favors the first child for the original mover.
        out.append(
            dict(
                family=p['family'],
                ply=p['ply'],
                teacher=target[1] - target[0],
                predicted=int(s[1] - s[0]),
                balanced=max(map(abs, target)) <= 200,
            )
        )
    return out


def absolute(raw, rows):
    pred = integer(raw, rows)
    result = training.metrics(pred, rows)
    cp = rows['score'].astype(float)
    p = 1 / (1 + np.exp(-np.clip(training.SLOPE * pred, -100, 100)))
    y = rows['result'] / 2
    bins = np.minimum(9, (p * 10).astype(int))
    result['reliability'] = [
        dict(
            bin=i,
            n=int((bins == i).sum()),
            forecast=float(p[bins == i].mean()),
            outcome=float(y[bins == i].mean()),
        )
        for i in np.unique(bins).tolist()
    ]
    mask = np.abs(cp) <= 200
    if mask.any():
        result['balanced'] = training.metrics(pred[mask], rows[mask])
    result['calibration_offset_cp'] = float(np.mean(pred - cp))
    return result


def retrospective(path, pretrained, train_keys):
    from .msh1355_audit import pack

    evidence = gcp.GCSStore('gs://mshogi-experiments-216675633801/runs/MSH-135.6/trace-v1')
    cases = [objects.get(evidence, f'cases/{n:03d}-{side}.json.gz') for n in range(16) for side in range(2)]
    req = []
    for case in cases:
        req.extend(
            dict(
                record=case['children'][choice]['record'],
                depth=case['common_depth'],
                nodes=case['budget'],
                qscore=True,
            )
            for choice in ('played', 'alternative')
        )
    probes = panels.probe(path, req)
    out = []
    for i, c in enumerate(cases):
        a, b = [c['children'][k] for k in ('played', 'alternative')]
        # Child scores are from the opponent. Played minus alternative is the mover's gain by switching.
        deltas = [
            x['score'] - y['score']
            for x, y in zip(a['search']['classical'], b['search']['classical'], strict=True)
        ]
        ap, bp = probes[2 * i : 2 * i + 2]
        ks = pairs.inputs(np.concatenate([pack(a['position']), pack(b['position'])]))
        out.append(
            dict(
                family=c['number'],
                side=c['side'],
                warning=c['hit'],
                material=min(deltas) >= 100,
                classical=deltas[-1],
                native_static=ap['static'] - bp['static'],
                native_q=ap['qscore'] - bp['qscore'],
                native_depth=(
                    ap['score'] - bp['score'] if ap['depth'] == bp['depth'] == c['common_depth'] else None
                ),
                depths=[ap['depth'], bp['depth']],
                common=c['common_depth'],
                pretraining_overlap=bool(set(ks) & pretrained),
                continuation_overlap=bool(set(ks) & train_keys),
            )
        )
    return out


def measure(path, source, data, matched, old_keys):
    raw = path.read_bytes()
    pretrained = set(old_keys)
    training_keys = (pretrained - set(matched['locked'])) | {
        k
        for p in matched['pairs']
        if p['role'] == 'train' and p['labels'][1] is not None
        for k in p['child_keys']
    }
    banks = {}
    for role, key in [('development', panels.DEV_PANEL), ('confirmation', panels.CONFIRM_PANEL)]:
        roots = objects.get(source, key)['roots']
        banks[role] = bank(path, raw, roots, pretrained)
    return dict(
        banks=banks,
        held_pairs=held_pairs(raw, matched['pairs']),
        absolute=absolute(raw, data.pilot_panel),
        tactics=panels.tactics(path),
        speed=panels.speed(path),
        authored=panels.authored(path),
        retrospective=retrospective(path, pretrained, training_keys),
    )
