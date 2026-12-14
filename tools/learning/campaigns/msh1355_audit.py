"""Reproduce pilot exports and measure mover labels, clipping and calibration."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import gzip
import io
import json
from pathlib import Path

import numpy as np
import torch

from tools.experiments import gcp
from tools.experiments.core import decode, digest
from tools.learning import chu_template as chu, fit, shards, stack, template
from tools.learning.campaign import objects
from . import msh1352 as pilot, msh1355 as study, msh1355_losses as game


def checked(store, ref):
    raw = store.get(ref['key'])
    if digest(raw) != ref['sha256']:
        raise ValueError(f'wrong content for {ref["key"]}')
    return raw


def local_shards(store, ref, work, prefix):
    manifest = objects.fetch(store, ref)
    paths = []
    for i, part in enumerate(manifest['parts']):
        dest = work / f'{prefix}-{i}.bin'
        dest.write_bytes(checked(store, part))
        paths.append(str(dest))
    return paths


def load_model(source, name, floating=True):
    saved = objects.get(source, f'fits/{name}/fit.json')
    data = checked(source, saved['model'])
    shape, profile, feature, p = template.decode(data)
    if (profile, feature, shape) != (chu.PROFILE, chu.PIECE_SQUARE, chu.make(64).shape()):
        raise ValueError('archived fit differs from A0')
    w = shape['width']
    result = dict(
        id=digest(data),
        data=data,
        fit=saved,
        rows=p['rows'].reshape(-1, w),
        bias=p['bias'],
        head=p['head'],
        offset=p['head_bias'][0],
    )
    if floating:
        latest = objects.get(source, f'checkpoints/{name}/update-000015625.json')['latest.pt']
        checkpoint = torch.load(io.BytesIO(checked(source, latest)), map_location='cpu', weights_only=True)
        torch.manual_seed(checkpoint['spec']['config']['seed'])
        model = chu.make(w)
        movement = {}
        for parameter, initial in model.state_dict().items():
            delta = checkpoint['model'][parameter] - initial
            movement[parameter] = dict(
                rms_delta=float(delta.square().mean().sqrt()), max_abs_delta=float(delta.abs().max())
            )
        result['movement_from_initialization'] = movement
        model.load_state_dict(checkpoint['model'])
        if template.export(model) != data or checkpoint['state']['history'][-1]['updates'] != 15625:
            raise ValueError('checkpoint export or optimizer exposure differs')
        result.update(model=model.eval(), config=checkpoint['spec']['config'], checkpoint=latest)
    return result


def pack(position):
    # Independently map core pieces to the packed layout used by the supplier.
    bases = 'P GB L RC Cu Si G FL BT DE K Ki Ph SM VM R B DH DK Ln FK'.split()
    promoted = [b for b in bases if b not in ('K', 'Ln', 'FK')]
    packed = np.zeros(1, dtype=chu.DTYPE)
    packed['side'] = game.SIDES.index(position['side'])
    for at, piece in position['pieces']:
        kind = piece['base']
        if at in position['protection']['squares']:
            face = {('Ln', False): 39, ('Ki', True): 40}[kind, piece['promoted']]
        else:
            face = 21 + promoted.index(kind) if piece['promoted'] else bases.index(kind)
        packed['board'][0, (at[1] - 1) * 12 + 12 - at[0]] = 1 + face + 41 * game.SIDES.index(piece['side'])
    return packed


def integer_board_score(model, position):
    active = chu.inputs(pack(position), chu.PIECE_SQUARE, 1)[0][0]
    lanes = np.concatenate(
        [
            np.clip(
                model['rows'][indices[indices < chu.INPUTS]].sum(0) + model['bias'], 0, template.FIRST_SCALE
            )
            for indices in active
        ]
    )
    total = int(model['offset'] + lanes @ model['head'])
    divisor = template.FIRST_SCALE * template.HEAD_SCALE
    return (abs(total) + divisor // 2) // divisor * (1 if total >= 0 else -1)


def diagram(seed, given, rotate):
    record = deepcopy(seed)
    state = record['root']['state']
    state['board'] = [None] * 144
    side = given['turn']
    state['side'] = game.SIDES[game.SIDES.index(side) ^ rotate]
    for piece in given['board']:
        file, rank = piece['at']
        index = (rank - 1) * 12 + 12 - file
        kind = piece['piece']
        state['board'][143 - index if rotate else index] = dict(
            side=game.SIDES[game.SIDES.index(piece['side']) ^ rotate],
            base=kind.rstrip('+'),
            promoted=kind.endswith('+'),
        )
    return record


def semantic_controls(models):
    fixtures = json.loads(Path('docs/m4/chu/fixtures.json').read_text())['fixtures']
    cases = {f['id']: f['given'] for f in fixtures}
    seed = json.loads(Path('tools/strength/data/chu-tactics-v1.json').read_text())['positions'][0]['record']
    out = []
    for name in (
        'CHU-ROYAL-BOTH-COMPOUND',
        'CHU-LION-NEW-PROMOTED-PROTECTION',
        'CHU-PROMOTE-Ki-YES',
        'CHU-PROMOTE-DE-YES',
        'CHU-PROMOTE-R-YES',
        'CHU-PROMOTE-P-YES',
    ):
        given = cases[name]
        action = given.get('action') or given['commands'][0]
        actions = [None, action]
        if 'PROMOTE-' in name:
            actions.append(dict(action, promote=False))
        for specified in actions:
            pair = []
            for rotate in (False, True):
                record = diagram(seed, given['root'], rotate)
                moves = []
                if specified:

                    def square(at):
                        return [13 - at[0], 13 - at[1]] if rotate else at

                    moves.append(
                        {
                            'from': square(specified['from']),
                            'route': list(map(square, specified['route'])),
                            'promote': specified['promote'],
                        }
                    )
                node = game.prepare(record, moves)
                pos = node['position']
                board = pack(pos)
                key = digest(chu.keys(board)[0].tobytes())
                replayed = pilot.replay(dict(record=node['root']['record']['payload']))[-1]
                if replayed['key'] != key or replayed['side'] != int(board['side'][0]):
                    raise ValueError('independent rotation, actor, origin or protected Lion key differs')
                observed = game.judge(node['root']['record'], 3, 500000, pos['side'])
                if name == 'CHU-ROYAL-BOTH-COMPOUND':
                    expected = -1000000 if moves else 999999
                    if observed['telemetry']['score'] != expected:
                        raise ValueError('royal capture or mate-distance sign differs')
                if name == 'CHU-LION-NEW-PROMOTED-PROTECTION' and moves:
                    if pos['protection']['squares'] != [moves[0]['route'][-1]]:
                        raise ValueError('promoted Lion lacks its capture protection')
                pair.append(
                    dict(
                        key=key,
                        side=pos['side'],
                        protection=pos['protection'],
                        native=observed,
                        static={n: integer_board_score(m, pos) for n, m in models.items()},
                    )
                )
            if pair[0]['key'] != pair[1]['key'] or pair[0]['static'] != pair[1]['static']:
                raise ValueError('swapping colors, turn and orientation changed mover input or score')
            out.append(dict(case=name, action=specified, observations=pair))
    # An equal pair of Kings and Golds plus exactly one extra mover or
    # opponent piece. No royal is under attack in these diagrams.
    base = cases['CHU-PROMOTE-P-YES']['root']
    for kind in ('P', 'R', 'Ln'):
        for owner in game.SIDES:
            pair = []
            given = deepcopy(base)
            given['board'][-1] = dict(side=owner, piece=kind, at=[5, 6])
            for rotate in (False, True):
                node = game.prepare(diagram(seed, given, rotate))
                pos = node['position']
                t = game.judge(node['root']['record'], 2, 100000, pos['side'])['telemetry']
                if (owner == 'sente') != (t['score'] > 0) or not t['score']:
                    raise ValueError('extra material has the wrong mover sign')
                pair.append(
                    dict(
                        classical=t['score'],
                        mover=pos['side'],
                        static={n: integer_board_score(m, pos) for n, m in models.items()},
                    )
                )
            out.append(dict(case='extra-' + kind, owner=owner, observations=pair))
    return out


def training_scale(source, saved, model, work):
    """Least-squares positive multiplier without intercept on full training families."""
    paths = local_shards(source, saved['shards'], work, 'scale')
    _, rows = shards.dataset(paths)
    if np.any(rows['line'] < 160):
        raise ValueError('held or pilot screen rows in score calibration')
    counts = np.bincount(rows['line'])
    # Each contributing training family has equal total weight.
    dot_xy, dot_xx = 0.0, 0.0
    introws = np.vstack((model['rows'], np.zeros((1, 64), dtype=np.int64)))
    divisor = template.FIRST_SCALE * template.HEAD_SCALE
    for start in range(0, len(rows), 128):
        part = rows[start : start + 128]
        indices, _ = chu.inputs(part, chu.PIECE_SQUARE, 1)
        lanes = (introws[indices].sum(2) + model['bias']).clip(0, template.FIRST_SCALE)
        total = lanes.reshape(len(part), -1) @ model['head'] + model['offset']
        x = np.sign(total) * ((np.abs(total) + divisor // 2) // divisor)
        weights = 1 / counts[part['line']]
        dot_xy += np.sum(x * part['score'] * weights)
        dot_xx += np.sum(x**2 * weights)
    if not 0 < dot_xy or not dot_xx:
        raise ValueError('no positive calibrated score slope')
    return dict(
        rows=len(rows),
        families=int(np.count_nonzero(counts)),
        scale=dot_xy / dot_xx,
        method='family-weighted least squares through zero on all full-shallow training rows',
    )


def describe(rows, model):
    inputs, buckets = chu.inputs(rows, chu.PIECE_SQUARE, 1)
    net = model['model']
    pre, quantized, pred = [], [], []
    w = net.width
    introws = np.vstack((model['rows'], np.zeros((1, w), dtype=np.int64)))
    with torch.no_grad():
        for start in range(0, len(rows), 128):
            idx = inputs[start : start + 128]
            t = torch.from_numpy(idx)
            pre.append((net.rows(t.reshape(-1, idx.shape[-1])) + net.bias).reshape(-1, 2 * w).numpy())
            q = model['bias'] + introws[idx].sum(2)
            quantized.append(q.reshape(-1, 2 * w))
            pred.append(net(t, torch.from_numpy(buckets[start : start + 128])).numpy())
    pre = np.concatenate(pre)
    q = np.concatenate(quantized)
    pred = np.concatenate(pred).astype(np.float64)
    clipped = pre.clip(0, 1)
    total = q.clip(0, template.FIRST_SCALE) @ model['head'] + model['offset']
    div = template.FIRST_SCALE * template.HEAD_SCALE
    native = np.sign(total) * ((np.abs(total) + div // 2) // div)
    native = native.clip(-template.OUTPUT_LIMIT, template.OUTPUT_LIMIT)
    cp = rows['score'].astype(np.float64)
    result = rows['result'].astype(np.float64) / 2
    slope = model['config']['score_log_odds_per_cp']
    logistic = lambda x: 1 / (1 + np.exp(-x * slope))
    target = 0.75 * logistic(cp) + 0.25 * result
    expected = fit.tensors(rows, model['config'])[2].numpy()
    if not np.allclose(target, expected, rtol=0, atol=1e-7):
        raise ValueError('supplier and independent blended targets disagree')
    weights = net.head.detach().numpy().ravel()
    bias = float(net.head_bias.detach()[0])
    bounds = [bias + float(weights.clip(max=0).sum()), bias + float(weights.clip(min=0).sum())]
    eig = np.linalg.eigvalsh(np.cov(clipped, rowvar=False))[::-1]
    absolute = np.abs(pred - native)

    def metric(mask):
        return dict(
            n=int(mask.sum()),
            cp_mae=float(np.abs(native[mask] - cp[mask]).mean()),
            teacher=float(cp[mask].mean()),
            cp=float(native[mask].mean()),
            result=float(result[mask].mean()),
            predicted_probability=float(logistic(native[mask]).mean()),
            brier=float(np.square(logistic(native[mask]) - result[mask]).mean()),
        )

    groups = {}
    pieces = np.count_nonzero(rows['board'], axis=1)
    for field, categories in [
        ('side', rows['side']),
        ('phase', (pieces - 1) * 8 // 92),
        ('family', rows['line']),
        ('teacher_bin', np.digitize(cp, [-2000, -500, -200, 200, 500, 2000])),
    ]:
        groups[field] = {str(k): metric(categories == k) for k in np.unique(categories)}
    # Runs include only consecutive retained plies, matching absolute perspectives.
    absolute_pre = pre.reshape(-1, 2, w).copy()
    gote = rows['side'] == 1
    absolute_pre[gote] = absolute_pre[gote, ::-1]

    def runs(mask):
        duration = np.zeros((2, w), dtype=int)
        longest = duration.copy()
        for i, active in enumerate(mask):
            if (
                i == 0
                or rows['game'][i] != rows['game'][i - 1]
                or int(rows['ply'][i]) != int(rows['ply'][i - 1]) + 1
            ):
                duration.fill(0)
            duration = (duration + 1) * active
            longest = np.maximum(longest, duration)
        return longest.tolist()

    return dict(
        model=model['id'],
        checkpoint=model['checkpoint'],
        movement_from_initialization=model['movement_from_initialization'],
        shape=net.shape(),
        families=groups,
        preactivation_quantiles=np.quantile(pre, [0, 0.05, 0.5, 0.95, 1]).tolist(),
        integer_preactivation_quantiles=np.quantile(q / 127, [0, 0.05, 0.5, 0.95, 1]).tolist(),
        float_clip=[float((pre <= 0).mean()), float((pre >= 1).mean())],
        integer_clip=[float((q <= 0).mean()), float((q >= 127).mean())],
        inactive=int((clipped.var(0) == 0).sum()),
        eigenvalues=eig.tolist(),
        longest_observed_floor_run=runs(absolute_pre <= 0),
        longest_observed_ceiling_run=runs(absolute_pre >= 1),
        float_bounds=bounds,
        int_range=[int(native.min()), int(native.max())],
        quantization_mae=float(absolute.mean()),
        quantization_max=float(absolute.max()),
        endpoint_fraction=float(((native == native.min()) | (native == native.max())).mean()),
        target_outside_float_head=float(
            ((target < logistic(bounds[0])) | (target > logistic(bounds[1]))).mean()
        ),
    )


def reserve(store, source, evidence):
    """Check proposed fresh eight-ply endpoints against all earlier roles and played histories."""
    catalog = [
        decode(s)
        for s in game.native([game.ENGINES / 'selfplay', '--chu-openings', 64, 1355], {}).splitlines()
    ]
    targets = {c['family'] for c in catalog}
    min_pieces = min(pilot.replay(dict(record=c['record']))[-1]['pieces'] for c in catalog)
    reservation = objects.get(source, 'banks/reservation.json')
    used = {
        decode(line)['family'] for line in checked(source, reservation['openings']).splitlines()
    } & targets
    used.update(targets.intersection(objects.fetch(source, reservation['protected'])))
    for role in ('validation', 'full', 'deep'):
        manifest = objects.get(source, f'datasets/{role}/manifest.json')
        for part in manifest['raw_parts']:
            for history in objects.fetch(source, part['paths']):
                used.update(targets.intersection(history['keys']))

    def screen_prefix(path):
        result = objects.get(evidence, path)
        turns = result['turns']
        # Every Chu capture decreases occupancy. Once occupancy drops below all
        # candidate endpoints, the rest of that game cannot share their inputs.
        stop = next((i for i, t in enumerate(turns) if t['pieces'] < min_pieces), len(turns))
        record = dict(result['record'])
        record['events'] = record['events'][: len(result['settings']['opening']['events']) + stop]
        return targets.intersection(s['key'] for s in pilot.replay(dict(record=record, first=0)))

    paths = [
        f'screen/{name}/{n:03d}/swap-{s}.json.gz' for n in range(128) for name in study.FITS for s in (0, 1)
    ]
    with ThreadPoolExecutor(max_workers=4) as threads:
        for hits in threads.map(screen_prefix, paths):
            used.update(hits)
    bank = [c for c in catalog if c['family'] not in used][:16]
    if len(bank) != 16 or len({c['family'] for c in bank}) != 16:
        raise ValueError('not enough independent fresh openings')
    return objects.save(store, 'banks/development-60+0.6.json', dict(seed=1355, openings=bank))


def audit(store, cfg, work):
    torch.set_num_threads(2)
    source = gcp.GCSStore(study.PILOT)
    evidence = gcp.GCSStore(study.PILOT_EVIDENCE)
    models = {n: load_model(source, n) for n in study.FITS}
    valid = models['full']['fit']['validation_shards']
    _, rows = shards.dataset(local_shards(source, valid, work, 'held'))
    counts = []
    for i in range(2):
        artifact = objects.get(evidence, f'jobs/msh1352-validation/task-{i:05d}.json')['parts']
        path = work / f'raw-{i}.bin'
        path.write_bytes(checked(source, artifact['bin']))
        _, raw_rows = shards.read(path)
        retained = 0
        for line in gzip.decompress(checked(source, artifact['jsonl.gz'])).splitlines():
            h = decode(line)
            group = raw_rows[raw_rows['game'] == h['game']]
            pilot.verify_game(h, group)
            first = len(h['record']['events']) - len(h['searches'])
            for row in group:
                ply = int(row['ply'])
                actor = h['record']['events'][first + ply]['actor']
                winner = h['outcome'].get('winner')
                expected = 1 if winner is None else 2 * (actor == winner)
                if (game.SIDES[int(row['side'])], int(row['score']), int(row['result'])) != (
                    actor,
                    h['searches'][ply][2],
                    expected,
                ):
                    raise ValueError('pre-move actor, outcome or search label mismatch')
            retained += len(group)
        counts.append(retained)
    panel = semantic_controls(models)
    fits = {}
    for name, model in models.items():
        parity = stack.native_parity(model['data'], work / 'models', game.ENGINES / 'mshogi')
        fits[name] = dict(describe(rows, model), native_parity=parity)
    ref = objects.save(
        store,
        'audit/pilot-panel.json.gz',
        dict(
            semantic=panel,
            raw_rows=counts,
            fits=fits,
            scale=training_scale(source, models['full']['fit'], models['full'], work),
        ),
    )
    return dict(
        held_rows=len(rows),
        families=len(np.unique(rows['line'])),
        results=ref,
        fresh=reserve(store, source, evidence),
        semantics_passed=True,
    )
