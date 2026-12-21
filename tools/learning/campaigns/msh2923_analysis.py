"""Recompute prespecified checkpoint contrasts from saved family-level evidence."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from .msh2923 import ARMS, SEEDS, STEPS

THRESHOLD = 0.210
EXPOSURES = np.array(STEPS) * 1024


def family_curve(curve, split, field):
    keys = sorted(curve[0][split]['families'], key=int)
    if any(set(c[split]['families']) != set(keys) for c in curve):
        raise ValueError('incomplete family curve')
    return np.array([[c[split]['families'][k][field] for k in keys] for c in curve])


def area(values, start=0):
    x = np.log1p(EXPOSURES[start:])
    return (np.diff(x)[:, None] * (values[start:-1] + values[start + 1 :]) / 2).sum(0) / (x[-1] - x[0])


def crossing(loss):
    observed = np.flatnonzero(loss <= THRESHOLD)
    return int(EXPOSURES[observed[0]]) if len(observed) else None


def paired(a, b):
    if a.shape != b.shape or not len(a):
        raise ValueError('unpaired families')
    draws = np.random.default_rng(292303).integers(len(a), size=(10000, len(a)))
    d = a - b
    return dict(
        n=len(a), difference=float(d.mean()), ci95=np.quantile(d[draws].mean(1), [0.025, 0.975]).tolist()
    )


def ranking(roots, group, role='confirmation', phase=None):
    families = {}
    for r in roots:
        if r['role'] != role or (phase and r['phase'] != phase) or group not in r['groups']:
            continue
        v = r['groups'][group]
        n = v['right'] + v['wrong'] + v['tied']
        if n:
            families.setdefault(r['family'], []).append((v['right'] + 0.5 * v['tied']) / n)
    return {f: np.mean(values) for f, values in families.items()}


def analyze(data):
    summary = {}
    for seed in SEEDS:
        curves = {a: data[f'{seed}/{a}'] for a in ARMS}
        curves['frozen'] = [data['frozen']] * len(STEPS)
        held = {a: family_curve(c, 'held', 'brier') for a, c in curves.items()}
        dev = {a: family_curve(c, 'development', 'brier') for a, c in curves.items()}
        mapped = held['mapped']
        seed_report = {}
        for arm, c in curves.items():
            b = held[arm]
            m = c[-1]
            d = area(mapped)
            other = area(b)
            scores = {}
            for role in ('confirmation', 'fork'):
                for group in (
                    'all',
                    'balanced',
                    'consequential',
                    'unfamiliar',
                    'familiar',
                    'promotion',
                    'compound',
                    'compound_or_promotion',
                    'different_reply_danger',
                ):
                    for phase in (
                        [None, 'opening', 'middle'] if group == 'all' and role == 'confirmation' else [None]
                    ):
                        one = ranking(curves['mapped'][-1]['ranking'], group, role, phase)
                        two = ranking(m['ranking'], group, role, phase)
                        if one.keys() != two.keys():
                            raise ValueError('unpaired judgment group')
                        if one:
                            k = sorted(one)
                            a = np.array([one[f] for f in k])
                            z = np.array([two[f] for f in k])
                            scores['/'.join(filter(None, [role, group, phase]))] = dict(
                                accuracy=float(z.mean()), mapped_minus=paired(a, z)
                            )
            seed_report[arm] = dict(
                held_brier=b.mean(1).tolist(),
                development_brier=dev[arm].mean(1).tolist(),
                held_mae=family_curve(c, 'held', 'mae').mean(1).tolist(),
                blended=family_curve(c, 'held', 'blended').mean(1).tolist(),
                area=float(other.mean()),
                post128=float(area(b, 1).mean()),
                first_crossing=crossing(dev[arm].mean(1)),
                mapped_area_reduction=1 - float(d.mean() / other.mean()),
                mapped_minus_area=paired(d, other),
                mapped_minus_post128=paired(area(mapped, 1), area(b, 1)),
                mapped_minus_brier=[paired(x, y) for x, y in zip(mapped, b, strict=True)],
                mapped_minus_final_mae=paired(
                    family_curve(curves['mapped'], 'held', 'mae')[-1], family_curve(c, 'held', 'mae')[-1]
                ),
                ordering=scores,
            )
        summary[str(seed)] = seed_report
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('curves', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    args.report.write_text(
        json.dumps(analyze(json.loads(gzip.decompress(args.curves.read_bytes()))), indent=2)
    )
