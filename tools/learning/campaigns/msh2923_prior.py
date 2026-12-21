"""Reproduce the exposed frozen-head diagnostic on the MSH-292.2 archive only."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from tools.learning import fit, shards
from . import msh2922 as probe, msh2922_mapping as mapping


def evaluate(folder):
    archive = json.loads(
        gzip.decompress(
            probe.checked(
                folder / 'analysis.json.gz',
                '74a8afb1b2b1c0cebdcb484b2fb7ee184d654522028e8589f259ea2e3472f4e2',
            )
        )
    )
    inventory = probe.read(folder / 'ledger.json')['objects']
    paths = []
    for key, ref in sorted(inventory.items()):
        if '/datasets/validation/part-' in key:
            path = folder / Path(key).name
            probe.checked(path, ref['sha256'])
            paths.append(path)
    rows = shards.dataset(paths)[1]
    raw = probe.checked(next(folder.glob('epoch-032-*.nnue')), probe.SHOGI_ID)
    fam = rows['line']
    points = rows['result'] / 2
    families = np.unique(fam)
    by_family = {}
    report = {}
    draws = np.random.default_rng(292301).integers(len(families), size=(10000, len(families)))
    if (len(rows), len(families)) != (7809, 32):
        raise ValueError('incorrect archived validation population')
    for control in ('mapped', 'piece', 'spatial', 'random'):
        _, parts, _, _ = mapping.project(raw, 'shogi', control)
        scores, _ = probe.forward(parts, rows)
        p = 1 / (1 + np.exp(-scores * fit.LOG_ODDS_PER_CP))
        old = archive['variants']['shogi-' + control]['validation']
        for result, name in [(1, 'win_pred'), (0, 'loss_pred')]:
            np.testing.assert_allclose(p[points == result].mean(), old['overall'][name], atol=1e-12)
        # One opening is sampled as a unit with all its plies, colors and outcomes.
        groups = []
        for f in families:
            w, l = p[(fam == f) & (points == 1)], p[(fam == f) & (points == 0)]
            groups.append((w.sum(), len(w), l.sum(), len(l)))
        groups = np.array(groups)

        def gap(a):
            return a[..., 0] / a[..., 1] - a[..., 2] / a[..., 3]

        boot = gap(groups[draws].sum(1))
        by_family[control] = boot
        report[control] = dict(
            win=old['overall']['win_pred'],
            loss=old['overall']['loss_pred'],
            gap=float(gap(groups.sum(0))),
            ci95=np.quantile(boot, [0.025, 0.975]).tolist(),
            brier=old['overall']['brier'],
            mae=old['overall']['points_mae'],
            reliability=old['reliability'],
            families=len(groups),
            family_sufficient_statistics=dict(zip(map(str, families), groups.tolist(), strict=True)),
        )
    for k in ('piece', 'spatial', 'random'):
        report[k]['mapped_minus_control_ci95'] = np.quantile(
            by_family['mapped'] - by_family[k], [0.025, 0.975]
        ).tolist()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(evaluate(args.archive), indent=2))
