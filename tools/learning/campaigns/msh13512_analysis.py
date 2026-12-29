"""Family-paired contrasts on replicated fits, with interaction and missing-family counts."""

import argparse
import json
from pathlib import Path

import numpy as np

from . import msh13512 as study
from .msh13512_screen import interval


def compare(results):
    fits = {(r['arm'], r['seed']): r for r in results}
    expected = {(arm, seed) for arm in study.ARMS for seed in study.SEEDS}
    if set(fits) != expected or len(results) != len(expected):
        raise ValueError('need one result per matching arm and seed')
    ref = results[0]
    for r in results:
        if any(r[k] != ref[k] for k in ('input', 'batch', 'width', 'steps')) or r['native_parity'] != 449:
            raise ValueError('incompatible training work, data, or native parity')
    out = {}
    factors = [('units', 'cp', 'logit'), ('sharing', 'local', 'shared'), ('target', 'blend', 'score')]
    names = {a: a.split('-') for a in study.ARMS if not a.endswith('huber')}
    for seed in study.SEEDS:
        for role in ('development', 'validation'):
            f = {a: fits[a, seed][role]['families'] for a in study.ARMS}
            ids = sorted(f[ref['arm']])
            if any(set(z) != set(ids) for z in f.values()):
                raise ValueError('family mismatch')
            for band in ('all', 'balanced'):
                keys = [k for k in ids if f[ref['arm']][k][band] is not None]
                if not keys:
                    raise ValueError('empty evaluation band')
                v = {a: np.array([f[a][k][band]['mae'] for k in keys]) for a in study.ARMS}
                base = 'cp-local-blend'
                contrasts = {}
                # Positive means cp of error removed. Conditional contrasts expose
                # interactions that a single average main effect could conceal.
                for axis, (label, old, new) in enumerate(factors):
                    effects = []
                    for arm, tokens in names.items():
                        if tokens[axis] != old:
                            continue
                        to = tokens.copy()
                        to[axis] = new
                        effect = v[arm] - v['-'.join(to)]
                        effects.append(effect)
                        contrasts[label + '/' + arm] = interval(effect)
                    contrasts[label + '/mean'] = interval(np.mean(effects, axis=0))
                for arm, control in [
                    ('logit-shared-huber', 'logit-shared-score'),
                    ('logit-shared-huber', base),
                ]:
                    contrasts[arm + '/' + control] = interval(v[control] - v[arm])
                out[f'{seed}/{role}/{band}'] = dict(
                    families=len(keys),
                    absent=len(ids) - len(keys),
                    mae={a: float(y.mean()) for a, y in v.items()},
                    paired_gain_cp=contrasts,
                )
    return out


def score_gate(contrasts, orders):
    """Stop only a replicated failure on all three endpoints, preserving discordant evidence."""
    outcomes = []
    for seed in study.SEEDS:

        def gain(band):
            mae = contrasts[f'{seed}/validation/{band}']['mae']
            return 1 - mae['logit-shared-huber'] / mae['cp-local-blend']

        ranks = {}
        for arm in ('logit-shared-huber', 'cp-local-blend'):
            by_family = {}
            for r in orders[str(seed)][arm]:
                v = r['model']
                if v['n']:
                    by_family.setdefault(r['family'], []).append((v['right'] + 0.5 * v['ties']) / v['n'])
            ranks[arm] = {f: np.mean(scores) for f, scores in by_family.items()}
        a, b = ranks['logit-shared-huber'], ranks['cp-local-blend']
        if not a or set(a) != set(b):
            raise ValueError('incomplete paired ordering panel')
        d = interval([a[f] - b[f] for f in a])
        outcomes.append(dict(seed=seed, all=gain('all'), balanced=gain('balanced'), ordering=d))
    return dict(
        seeds=outcomes,
        broad_and_balanced=all(x['all'] >= 0.1 and x['balanced'] >= 0.1 for x in outcomes),
        play=not all(x['all'] <= 0 and x['balanced'] <= 0 and x['ordering']['mean'] <= 0 for x in outcomes),
    )


def strength_gate(first, second):
    """Pessimistic family score for each seed. Both colors and both seeds share a family unit."""
    from .msh13512_screen import paired_scores

    if {r['candidate'] for r in first} == {r['candidate'] for r in second} or {
        r['opponent'] for r in first
    } != {r['opponent'] for r in second}:
        raise ValueError('need two candidates against one opponent')
    means, families = [], []
    for games in (first, second):
        summary = paired_scores(games)
        scores = {}
        for g in games:
            scores[g['family']] = scores.get(g['family'], 0.0) + (g['score'] or 0.0) / 2
        means.append(summary)
        families.append(scores)
    a, b = families
    if set(a) != set(b) or len(a) != 48:
        raise ValueError('need both seeds on the same 48 families')
    pooled = interval([(a[f] + b[f]) / 2 for f in a])
    return dict(
        seeds=means,
        pooled_lower=pooled,
        screen_classical=all(s['lower']['mean'] >= 0.55 for s in means) and pooled['ci95'][0] > 0.5,
    )


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    cmds = p.add_subparsers(dest='operation', required=True)
    cmds.add_parser('fits').add_argument('results', nargs='+', type=Path)
    offline = cmds.add_parser('offline')
    offline.add_argument('contrasts', type=Path)
    offline.add_argument('orders', type=Path)
    game = cmds.add_parser('play')
    game.add_argument('seed1', type=Path)
    game.add_argument('seed2', type=Path)
    args = p.parse_args()
    if args.operation == 'fits':
        result = compare([json.loads(f.read_text()) for f in args.results])
    elif args.operation == 'offline':
        result = score_gate(json.loads(args.contrasts.read_text()), json.loads(args.orders.read_text()))
    else:
        result = strength_gate(json.loads(args.seed1.read_text()), json.loads(args.seed2.read_text()))
    print(json.dumps(result, indent=2))
