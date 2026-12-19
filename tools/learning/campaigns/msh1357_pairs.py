"""Reconstruct the first fork of two already played histories and judge its two retained children."""

from collections import Counter
import gzip

import numpy as np
from tools.experiments import gcp
from tools.experiments.core import decode, digest
from tools.learning import chu_template as chu, fit, shards
from tools.learning.campaign import objects
from . import msh1352 as pilot, msh1355 as prior, msh1355_panels as panels, msh1355_training as training

PAIRS = 'data/matched-pairs.json.gz'


def inputs(rows):
    return [digest(k.tobytes()) for k in shards.keys(rows)]


def describe(row):
    return dict(
        board=row['board'].tolist(),
        side=int(row['side']),
        result=int(row['result']),
        original_cp=int(row['score']),
    )


def games(source, role):
    manifest = objects.get(source, 'datasets/' + role + '/manifest.json')
    for part in manifest['raw_parts']:
        traces = objects.fetch(source, part['paths'])
        raw = source.get(part['key'].removesuffix('.bin') + '.jsonl.gz')
        for path, line in zip(traces, gzip.decompress(raw).splitlines(), strict=True):
            h = decode(line)
            if path['game'] != h['line'] or h['line'] != h['game']:
                raise ValueError('history identifiers differ')
            if h['game'] < 160 + manifest['games']:
                yield h, path['keys']


def panel_keys(study):
    result = set()
    for key in (panels.DEV_PANEL, panels.CONFIRM_PANEL):
        for r in objects.get(study, key)['roots']:
            values = [r['info'], *r['info']['children']]
            rows = np.zeros(len(values), chu.DTYPE)
            rows['board'] = [v['board'] for v in values]
            rows['side'] = [v['side'] for v in values]
            result.update(inputs(rows))
    return result


def same_depth(records, budget):
    runs = panels.probe('classical', [dict(record=r, depth=64, nodes=budget) for r in records])
    common = min(r['depth'] for r in runs)
    if not common or any(r['score'] is None or r['terminal'] is not None for r in runs):
        return None
    aligned = [
        (
            r
            if r['depth'] == common
            else panels.probe('classical', [dict(record=record, depth=common, nodes=budget)])[0]
        )
        for record, r in zip(records, runs, strict=True)
    ]
    if any(r['depth'] != common or r['score'] is None or abs(r['score']) >= 999744 for r in aligned):
        return None
    return dict(
        budget=budget,
        depth=common,
        child_cp=[r['score'] for r in aligned],
        achieved=[r['depth'] for r in runs],
        nodes=[r['nodes'] for r in runs],
    )


def prepare(store, cfg, work, index):
    source, study = gcp.GCSStore(prior.PILOT), gcp.GCSStore(prior.STORE)
    data = training.Data(source, work)
    panels_only = panel_keys(study)
    # Protect even non-quiet visits in frozen validation families, as in the read-only audit.
    protect = set(panels_only)
    for role in ('validation', 'full'):
        manifest = objects.get(source, f'datasets/{role}/manifest.json')
        for part in manifest['raw_parts']:
            for path in objects.fetch(source, part['paths']):
                n = path['game']
                if role == 'validation' or fit.held_out(np.array([n]), 16)[0]:
                    protect.update(path['keys'])
    protect.update(objects.fetch(source, objects.get(source, 'banks/reservation.json')['protected']))
    seen = set(inputs(data.pool['full']))
    held_exclusions = seen | panels_only
    lookup = {}
    for role in ('full', 'deep'):
        rows = data.rows[role]
        lookup[role] = {(int(r['line']), int(r['ply'])): r for r in rows[rows['line'] < 735]}
    pairs, counts = [], Counter()
    for (a, ka), (b, kb) in zip(games(source, 'full'), games(source, 'deep')):
        n = a['game']
        ea, eb = a['record']['events'], b['record']['events']
        if b['game'] != n or ea[:8] != eb[:8]:
            raise ValueError('mismatched opening histories')
        if not (a['outcome'] and b['outcome']):
            counts['unfinished'] += 1
            continue
        i = next((p for p, (x, y) in enumerate(zip(ea[8:], eb[8:])) if x != y), None)
        if i is None or ka[i + 1] == kb[i + 1]:
            counts['same_child_or_no_fork'] += 1
            continue
        if ka[: i + 1] != kb[: i + 1]:
            raise ValueError('different boards on common history')
        rows = [lookup[role].get((n, i + 1)) for role in ('full', 'deep')]
        if any(r is None for r in rows):
            counts['missing_packed_child'] += 1
            continue
        child_keys = inputs(np.array(rows, dtype=chu.DTYPE))
        if child_keys != [ka[i + 1], kb[i + 1]]:
            raise ValueError('packed children differ from path records')
        role = 'held' if fit.held_out(np.array([n]), 16)[0] else 'train'
        keys = {ka[i], *child_keys}
        if keys & (protect if role == 'train' else held_exclusions):
            counts[role + '_overlap'] += 1
            continue
        records = [dict(h['record'], events=h['record']['events'][: 8 + i + 1]) for h in (a, b)]
        for r, k in zip(records, child_keys, strict=True):
            if pilot.replay(dict(record=r))[-1]['key'] != k:
                raise ValueError('native replay differs from packed child')
        labels = [same_depth(records, budget) for budget in (8000, 32000)]
        pairs.append(
            dict(
                role=role,
                family=n,
                ply=i,
                parent_key=ka[i],
                child_keys=child_keys,
                actions=[h['record']['events'][8 + i]['command']['action'] for h in (a, b)],
                rows=[describe(r) for r in rows],
                labels=labels,
            )
        )
        counts[role] += 1
    # Deep held children are not necessarily in the shallow held path set.
    locked = {k for p in pairs if p['role'] == 'held' for k in [p['parent_key'], *p['child_keys']]}
    filtered = [
        p
        for p in pairs
        if p['role'] == 'held' or not locked.intersection([p['parent_key'], *p['child_keys']])
    ]
    counts['train_overlap_with_held_fork'] = len(pairs) - len(filtered)
    # Persist counts even if fresh terminal/mate labels censor a family.
    for role in ('train', 'held'):
        group = [p for p in filtered if p['role'] == role and p['labels'][1] is not None]
        counts[role + '_usable_families'] = len(group)
    ref = objects.save(
        store, PAIRS, dict(pairs=filtered, counts=dict(counts), locked=sorted(locked | panels_only))
    )
    return dict(data=ref, counts=dict(counts))
