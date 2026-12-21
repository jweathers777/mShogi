"""Fresh-table native probes and family-separated Chu move-choice panels."""

import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from tools.experiments import gcp
from tools.experiments.core import decode, digest, encode
from tools.learning import chu_template as chu, shards, stack
from tools.learning.campaign import objects
from . import msh1355 as study, msh1355_losses as game
from .msh1355_audit import checked, local_shards

BIN = Path('/opt/engines/chu_study')
ROOT = Path(__file__).resolve().parents[3]
DEV_PANEL = 'controls/panels/development.json.gz'
CONFIRM_PANEL = 'controls/panels/confirmation.json.gz'


def probe(model, requests):
    if not requests:
        return []
    payload = b''.join(encode(r) for r in requests)
    output = subprocess.check_output([str(BIN), str(model)], input=payload)
    result = [decode(line) for line in output.splitlines()]
    if len(result) != len(requests):
        raise ValueError('incomplete native probe')
    return result


def subrecord(game_report, offset):
    record = game_report['record']
    return dict(record, events=record['events'][: len(game_report['settings']['opening']['events']) + offset])


def child(record, action):
    node = game.prepare(record, [action])
    return node['root']['record']['payload']


def path_for(store, ref, work):
    identity = ref['sha256']
    path = work / (identity + '.nnue')
    if not path.exists():
        path.write_bytes(checked(store, ref))
    return str(path)


def prepare(store, cfg, work, index):
    source = gcp.GCSStore(study.PILOT)
    evidence = gcp.GCSStore(study.PILOT_EVIDENCE)
    protected = set()
    for name in ('full', 'deep', 'validation'):
        model = objects.get(source, 'fits/' + ('full' if name == 'validation' else name) + '/fit.json')
        paths = local_shards(
            source, model['validation_shards' if name == 'validation' else 'shards'], work, name
        )
        for path in paths:
            protected.update(key.tobytes() for key in shards.keys(shards.read(path)[1]))
    families = sorted(set(range(128)) - set(study.FAMILIES), key=lambda n: objects.rank(135503, n))
    result = {}
    for role, indices, key in [
        ('development', families[:16], DEV_PANEL),
        ('confirmation', families[16:32], CONFIRM_PANEL),
    ]:
        roots = []
        for i, n in enumerate(indices):
            swap = i % 2
            stem = f'screen/full/{n:03d}/swap-{swap}'
            meta = objects.get(evidence, stem + '.result.json')
            raw = gzip.decompress(evidence.get(stem + '.json.gz'))
            if digest(raw) != meta['report_sha256']:
                raise ValueError('source game hash changed')
            played = decode(raw)
            # Two parts of the played history, chosen without rankings or labels.
            used = set()
            for phase, fraction in [('opening', 0.1), ('middle', 0.5)]:
                start = int(fraction * len(played['turns']))
                for ply in range(start, len(played['turns'])):
                    if ply in used:
                        continue
                    record = subrecord(played, ply)
                    info = probe('classical', [dict(record=record, children=True)])[0]
                    if len(info['children']) < 2:
                        continue
                    row = np.zeros(1, chu.DTYPE)
                    row['board'] = info['board']
                    row['side'] = info['side']
                    identity = shards.keys(row)[0].tobytes()
                    if identity in protected:
                        continue
                    protected.add(identity)
                    used.add(ply)
                    judge = game.judge(
                        game.prepare(record)['root']['record'], 7, 1000000, game.SIDES[info['side']]
                    )
                    if judge['kind'] != 'choice':
                        raise ValueError('ongoing root lacks a legal choice')
                    roots.append(
                        dict(
                            family=n,
                            phase=phase,
                            ply=ply,
                            record=record,
                            info=info,
                            reference=judge['choice'],
                            recorded=played['turns'][ply]['action'],
                            judge=judge,
                            source=stem,
                        )
                    )
                    break
        if {r['family'] for r in roots} != set(indices):
            raise ValueError('incomplete independent root panel')
        result[role] = objects.save(store, key, dict(families=indices, roots=roots))
    return result


def actual_loss(root, choice, cache):
    # All siblings get identical completed child depths. Retain the lower
    # budget reading for sensitivity and never compare partial iterations.
    def score(move, depth):
        key = (root['family'], root['phase'], encode(move), depth)
        if key not in cache:
            after = game.prepare(root['record'], [move])
            side = after['position']['side']
            s = game.judge(after['root']['record'], depth, 1000000, side)
            cache[key] = dict(
                cp=-s['telemetry']['score'],
                achieved=s['telemetry']['completed_depth'],
                terminal=s['kind'] == 'finished',
                nodes=s['telemetry']['nodes'],
            )
        return cache[key]

    result = {}
    if 'info' in root:
        children = root['info']['children']
        chosen = next(c for c in children if c['action'] == choice)
        judged = [
            c['mover_cp3']
            for c in children
            if c['mover_cp3'] is not None and (c['child_depth'] == 3 or c['outcome'] is not None)
        ]
        if chosen['mover_cp3'] is not None and (chosen['child_depth'] == 3 or chosen['outcome'] is not None):
            low = 1 + sum(cp > chosen['mover_cp3'] for cp in judged)
            bounds = [low, low + len(children) - len(judged)]
        else:
            bounds = [1, len(children)]
        result['child_depth3_rank_bounds'] = bounds
        result['judged_legal_children'] = len(judged)
    for depth in (5, 7):
        pair = [score(m, depth) for m in (root['reference'], choice)]
        common = min([depth] + [x['achieved'] for x in pair if not x['terminal']])
        if common < depth:
            pair = [score(m, common) for m in (root['reference'], choice)]
        result[str(depth)] = dict(
            depth=common, reference=pair[0], played=pair[1], cp_loss=pair[0]['cp'] - pair[1]['cp']
        )
    return result


def paired_interval(differences):
    diffs = np.array(differences, dtype=float)
    if not len(diffs):
        raise ValueError('no paired families')
    rng = np.random.default_rng(135509)
    values = diffs[rng.integers(len(diffs), size=(10000, len(diffs)))].mean(1)
    return dict(mean=float(diffs.mean()), interval=np.quantile(values, [0.025, 0.975]).tolist(), n=len(diffs))


def panel_scores(model, roots, cache, repeats=1):
    req = [dict(record=r['record'], ms=600, depth=64) for r in roots for _ in range(repeats)]
    results = probe(model, req)
    grouped = {}
    observations = []
    for i, root in enumerate(roots):
        for run in results[i * repeats : (i + 1) * repeats]:
            if not run['pv']:
                raise ValueError('nonterminal fixed-time root lacks a move')
            loss = actual_loss(root, run['pv'][0], cache)
            grouped.setdefault(root['family'], []).append(loss['7']['cp_loss'])
            observations.append(dict(family=root['family'], phase=root['phase'], run=run, loss=loss))
    families = {str(k): float(np.mean(v)) for k, v in grouped.items()}
    return dict(
        families=families, mean_cp_loss=float(np.mean(list(families.values()))), observations=observations
    )


def search_audit(store, cfg, work, index):
    saved = 'controls/search-audit.json.gz'
    if store.exists(saved):
        report = objects.get(store, saved)
        return dict(
            results=dict(key=saved, sha256=digest(store.get(saved))),
            n=len(report['roots']),
            changed={e['name']: len(e['changed']) for e in report['experiments']},
        )
    pilot = gcp.GCSStore(study.PILOT)
    full = objects.get(pilot, 'fits/full/fit.json')['model']
    model = path_for(pilot, full, work)
    scale = objects.get(store, 'audit/pilot-panel.json.gz')['scale']['scale']
    roots = []
    for n in study.FAMILIES:
        for name in study.FITS:
            for s in (0, 1):
                report = objects.get(store, f'losses/screen/{name}/{n:03d}/swap-{s}.json.gz')
                for hit in report['cheap_crossings']:
                    if hit['stable']:
                        roots.append(
                            dict(
                                family=n,
                                fit=name,
                                side=s,
                                record=hit['record'],
                                played=hit['played']['action'],
                                alternative=hit['alternative'],
                                ply=hit['ply'],
                            )
                        )
                        break
    rows = []
    for tag, path, sc in [
        ('classical', 'classical', 1),
        ('compressed-classical', 'classical', 1 / scale),
        ('a0', model, 1),
        ('scaled-a0', model, scale),
    ]:

        def requests(policy, indices):
            return [
                dict(record=roots[i]['record'], depth=6, nodes=1000000, policy=policy, scale=sc, qscore=True)
                for i in indices
            ]

        indices = list(range(len(roots)))
        normal = probe(path, requests('normal', indices))
        off = probe(path, requests('off', indices))
        changed = [i for i in indices if normal[i]['pv'][:1] != off[i]['pv'][:1]]
        restored = {
            k: dict(zip(map(str, changed), probe(path, requests(k, changed)), strict=True))
            for k in ('aspiration', 'razoring', 'futility', 'delta', 'improving', 'singular')
        }
        child_requests = [
            dict(record=child(r['record'], r[k]), depth=1, nodes=1000000, qscore=True, scale=sc)
            for r in roots
            for k in ('played', 'alternative')
        ]
        children = probe(path, child_requests)
        rows.append(
            dict(
                name=tag,
                scale=sc,
                normal=normal,
                off=off,
                changed=changed,
                restored=restored,
                child_scores_from_opponent=children,
            )
        )
    # Verify the instrumented build against the actual frozen evaluator by
    # comparing deterministic nodes, PV and score before using its switches.
    for i, r in enumerate(roots):
        original = game.judge(game.prepare(r['record'])['root']['record'], 6, 1000000, game.SIDES[r['side']])
        t = original['telemetry']
        new = rows[0]['normal'][i]
        if (t['score'], t['nodes'], t['principal_variation']) != (new['score'], new['nodes'], new['pv']):
            raise ValueError('normal instrumented search differs from frozen classical')
    ref = objects.save(store, 'controls/search-audit.json.gz', dict(roots=roots, experiments=rows))
    return dict(results=ref, n=len(roots), changed={r['name']: len(r['changed']) for r in rows})


def speed(path):
    launcher = Path(stack.__file__).with_name('probe_rss.py')
    args = [str(stack.ENGINES / 'learned_speed'), '--chu', '100000', str(path)]
    reports = [decode(subprocess.check_output([sys.executable, str(launcher), *args])) for _ in range(3)]
    perf = shutil.which('perf')
    if perf:
        cmd = [perf, 'stat', '-x,', '-e', 'cycles,instructions,cache-references,cache-misses', *args]
        counter = subprocess.run(cmd, capture_output=True, text=True)
        counters = dict(status=counter.returncode, output=counter.stderr)
    else:
        counters = dict(status='unavailable', reason='perf executable absent from the pinned image')
    return dict(runs=reports, counters=counters)


def tactics(model, suites=('tactics', 'forcing')):
    summaries = {}
    for name in suites:
        inputs = json.loads((ROOT / 'tools/strength/data' / f'chu-{name}-v1.json').read_text())['positions']
        cases = [c for c in inputs if c['split'] == 'development']
        answers = probe(model, [dict(record=c['record'], depth=5, nodes=500000) for c in cases])
        misses = []
        for c, r in zip(cases, answers, strict=True):
            if not r['pv'] or r['pv'][0] not in c['answers']:
                misses.append(dict(case=c['id'], depth=r['depth'], pv=r['pv'], score=r['score']))
        summaries[name] = dict(total=len(cases), misses=misses)
    return summaries


def siblings(path, roots, floating):
    from tools.learning import template
    import torch

    raw = Path(path).read_bytes()
    shape, _, _, _ = template.decode(raw)
    children = [c for r in roots for c in r['info']['children']]
    rows = np.zeros(len(children), chu.DTYPE)
    for i, c in enumerate(children):
        rows['board'][i] = c['board']
        rows['side'][i] = c['side']
    indices, buckets = chu.inputs(rows, chu.PIECE_SQUARE, shape['output_buckets'])
    cases = [
        (a[a < chu.INPUTS].tolist(), b[b < chu.INPUTS].tolist(), int(k))
        for (a, b), k in zip(indices, buckets, strict=True)
    ]
    values = -np.array(template.integer_scores(raw, cases))
    with torch.no_grad():
        floats = -np.concatenate(
            [
                floating(
                    torch.from_numpy(indices[i : i + 256]), torch.from_numpy(buckets[i : i + 256])
                ).numpy()
                for i in range(0, len(rows), 256)
            ]
        )
    output = []
    start = 0
    for root in roots:
        children = root['info']['children']
        v = values[start : start + len(children)]
        f = floats[start : start + len(children)]
        start += len(children)
        alternatives = {encode(c['action']): i for i, c in enumerate(children)}
        # Keep terminal sibling rankings separate from learned static scores.
        ref = alternatives[encode(root['reference'])]
        observed = alternatives[encode(root['recorded'])]
        promotions = []
        for i, c in enumerate(children):
            if c['action']['promote']:
                j = alternatives.get(encode(dict(c['action'], promote=False)))
                if j is not None:
                    promotions.append(
                        dict(base=c['mover_piece']['base'], victims=c['victims'], delta=int(v[i] - v[j]))
                    )
        quiet = [i for i, c in enumerate(children) if c['victims'] == 0 and not c['action']['promote']]
        output.append(
            dict(
                family=root['family'],
                phase=root['phase'],
                reference_rank=1 + int(np.sum(v > v[ref])),
                tied_at_reference=int(np.sum(v == v[ref])),
                float_reference_rank=1 + int(np.sum(f > f[ref])),
                float_tied_at_reference=int(np.sum(f == f[ref])),
                reference_order_changes=int(np.sum(np.sign(f - f[ref]) != np.sign(v - v[ref]))),
                quantization_mae=float(np.abs(f - v).mean()),
                quantization_max=float(np.abs(f - v).max()),
                legal=len(v),
                quiet=len(quiet),
                distinct_scores=len(set(v.tolist())),
                quiet_distinct=len(set(v[quiet].tolist())),
                children=[
                    dict(
                        action=c['action'],
                        native_cp=int(v[i]),
                        float_cp=float(f[i]),
                        victims=c['victims'],
                        reply_mobility=c['reply_mobility'],
                        double_capture_replies=c['double_capture_replies'],
                        reply_royal_threat=c['reply_royal_threat'],
                    )
                    for i, c in enumerate(children)
                ],
                reference_minus_recorded=int(v[ref] - v[observed]),
                promotions=promotions,
                terminal_children=sum(c['outcome'] is not None for c in children),
            )
        )
    return output


def cache_proxy(model, roots):
    # Fresh tables in both arms. One warm-up search loads identical model rows;
    # the pressure arm additionally streams 256 MiB immediately before timing.
    requests = []
    for r in roots[:4]:
        for _ in range(3):
            for mode in ('warmup', 'warm', 'pressure'):
                requests.append(dict(record=r['record'], nodes=100000, depth=64, cache=mode))
    runs = probe(model, requests)
    return [
        dict(family=r['family'], mode=req['cache'], seconds=s['seconds'], nodes=s['nodes'], depth=s['depth'])
        for req, s, r in zip(requests, runs, [r for r in roots[:4] for _ in range(9)], strict=True)
    ]


def authored(model):
    # Replay identical optional routes both ways. For the capture pairs,
    # move only the victim one file off the landing square in the twin root.
    from copy import deepcopy
    from .msh1355_audit import diagram

    fixtures = {
        f['id']: f['given'] for f in json.loads((ROOT / 'docs/m4/chu/fixtures.json').read_text())['fixtures']
    }
    seed = json.loads((ROOT / 'tools/strength/data/chu-tactics-v1.json').read_text())['positions'][0][
        'record'
    ]
    pairs = []
    for base in ('P', 'Ki', 'DE', 'R', 'B', 'DH', 'DK'):
        f = fixtures['CHU-PROMOTE-' + base + '-YES']
        a = f['action']
        for rot in (False, True):

            def square(at):
                return [13 - at[0], 13 - at[1]] if rot else at

            move = {'from': square(a['from']), 'route': [square(at) for at in a['route']], 'promote': False}
            record = diagram(seed, f['root'], rot)
            pairs.append(
                ('promotion', base, rot, [child(record, move), child(record, dict(move, promote=True))])
            )
    for victim in ('P', 'R', 'Ln', 'DE+'):
        for rot in (False, True):
            children = []
            for final in ([5, 4], [6, 4]):
                base = deepcopy(fixtures['CHU-PROMOTE-R-YES']['root'])
                base['board'].append(dict(at=final, side='gote', piece=victim))
                record = diagram(seed, base, rot)
                origin, end = ([7, 8], [7, 9]) if rot else ([6, 5], [6, 4])
                children.append(child(record, {'from': origin, 'route': [end], 'promote': False}))
            pairs.append(('capture', victim, rot, children))
    runs = probe(model, [dict(record=c, nodes=500000, depth=1, qscore=True) for *_, cs in pairs for c in cs])
    result = []
    for i, (kind, base, rot, _) in enumerate(pairs):
        left, right = runs[i * 2 : i * 2 + 2]
        result.append(
            dict(
                kind=kind,
                base=base,
                rotated=rot,
                no=left,
                yes=right,
                mover_static_gain=left['static'] - right['static'],
                mover_quiescent_gain=left['qscore'] - right['qscore'],
            )
        )
    return result
