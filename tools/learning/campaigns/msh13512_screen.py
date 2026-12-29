"""Measure move ordering and play two native models on reserved Chu families.

'order' reads the archived confirmation panel's JSON or gzipped JSON.
'play' uses the native clock and replay code. Run disjoint ranges on isolated CPUs.
"""

import argparse
import gzip
import json
from pathlib import Path
import subprocess

import numpy as np

from tools.experiments.core import digest, encode
from tools.learning import chu_template as chu
from . import msh13512 as refit, msh1357_eval


def ordering(roots, raw, table, tempo, train_keys):
    """Same nonterminal, completed-depth children and same pairs for all predictions."""
    result = []
    for root in roots:
        kids = [
            c
            for c in root['info']['children']
            if c['outcome'] is None
            and c['child_depth'] == 3
            and c['mover_cp3'] is not None
            and abs(c['mover_cp3']) < 999744
        ]
        if len(kids) < 2:
            raise ValueError('incomplete depth-3 child labels')
        rows = np.zeros(len(kids), chu.DTYPE)
        rows['board'] = [c['board'] for c in kids]
        rows['side'] = [c['side'] for c in kids]
        keep = ~np.isin(chu.keys(rows), train_keys)
        truth = np.array([c['mover_cp3'] for c in kids])[keep]
        rows = rows[keep]
        if len(rows) < 2:
            raise ValueError('incomplete root after filtering')
        i, j = np.triu_indices(len(rows), k=1)
        delta = truth[i] - truth[j]
        predictions = {
            'classical': -refit.classical_scores(rows, table, tempo),
            'model': -msh1357_eval.integer(raw, rows),
        }
        entry = dict(family=root['family'], phase=root['phase'], excluded=int((~keep).sum()))
        for name, cp in predictions.items():
            entry[name] = msh1357_eval.paired(delta, cp[i] - cp[j])
        result.append(entry)
    return result


def read_panel(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == '.gz' else raw)['roots']


def play(args, *, prefix=(), report_store=None, series=None):
    rows = [json.loads(line) for line in args.bank.read_bytes().splitlines()]
    if not 0 <= args.first < args.end <= len(rows) or len({o['family'] for o in rows}) != len(rows):
        raise ValueError('invalid opening range or duplicated family')
    args.output.mkdir(parents=True, exist_ok=True)
    games = []
    for i in range(args.first, args.end):
        row = rows[i]
        for swap in (0, 1):
            ids = [args.candidate, args.opponent]
            request = dict(
                opening=row['record'],
                evaluators=ids[::-1] if swap else ids,
                clock=dict(base_ms=args.base_ms, increment_ms=args.increment_ms),
                max_plies=args.max_plies,
                wall_ms=args.wall_ms,
            )
            path = args.output / f'{i:05d}-{swap}.json.gz'
            key = f'games/{series}/{i:05d}-{swap}.json.gz'
            if report_store is not None and report_store.exists(key):
                raw = gzip.decompress(report_store.get(key))
            elif path.exists():
                raw = gzip.decompress(path.read_bytes())
            else:
                raw = subprocess.check_output(
                    [*prefix, args.binary, args.models],
                    input=encode(request),
                    timeout=240 + args.wall_ms / 1000,
                )
            report = json.loads(raw)
            if report['settings'] != request:
                raise ValueError('opening, evaluator, clock or game bounds differ')
            subprocess.run([*prefix, args.binary, '--replay'], input=raw, timeout=240, check=True)
            if report_store is not None:
                saved = gzip.compress(raw, 3, mtime=0)
                if not report_store.put(key, saved) and gzip.decompress(report_store.get(key)) != raw:
                    raise ValueError('conflicting clocked game')
            elif not path.exists():
                tmp = path.with_suffix('.partial')
                tmp.write_bytes(gzip.compress(raw, 3, mtime=0))
                tmp.replace(path)
            winner = (report['conclusion'] or {}).get('winner')
            if report['stop'] == 'conclusion':
                score = 0.5 if winner is None else int((winner == 'gote') == bool(swap))
            else:
                score = None
            games.append(
                dict(
                    report_sha256=digest(raw),
                    candidate=args.candidate,
                    opponent=args.opponent,
                    number=i,
                    family=row['family'],
                    swap=swap,
                    score=score,
                    stop=report['stop'],
                    plies=len(report['turns']),
                )
            )
    return games


def paired_scores(games):
    identities = {(g.get('candidate'), g.get('opponent')) for g in games}
    if len(identities) != 1:
        raise ValueError('mixed or missing match series')
    families = {}
    for g in games:
        sides = families.setdefault(g['family'], {})
        if g['swap'] in sides or g['swap'] not in (0, 1):
            raise ValueError('duplicate or invalid color')
        sides[g['swap']] = g['score']
    if not families or any(set(sides) != {0, 1} for sides in families.values()):
        raise ValueError('incomplete color pair')
    pairs = [list(s.values()) for s in families.values()]
    lo = [np.mean([0 if x is None else x for x in p]) for p in pairs]
    hi = [np.mean([1 if x is None else x for x in p]) for p in pairs]
    radius = np.sqrt(np.log(40) / (2 * len(pairs)))
    return dict(
        bounded_family_ci95=[max(0.0, np.mean(lo) - radius), min(1.0, np.mean(hi) + radius)],
        families=len(pairs),
        missing=sum(x is None for p in pairs for x in p),
        lower=interval(lo),
        upper=interval(hi),
    )


def interval(values):
    values = np.asarray(values, dtype=float)
    sample = np.random.default_rng(135212).choice(values, size=(10000, len(values)))
    return dict(mean=float(values.mean()), ci95=np.quantile(sample.mean(1), [0.025, 0.975]).tolist())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    order = commands.add_parser('order')
    order.add_argument('panel', type=Path)
    order.add_argument('model', type=Path)
    order.add_argument('study_binary', type=Path)
    order.add_argument('training_keys', type=Path, help='NumPy array of exact mover-relative Chu keys')
    play_cmd = commands.add_parser('play')
    for flag in ('bank', 'binary', 'models', 'output'):
        play_cmd.add_argument('--' + flag, type=Path, required=True)
    for flag in ('candidate', 'opponent'):
        play_cmd.add_argument('--' + flag, required=True)
    for flag in ('first', 'end'):
        play_cmd.add_argument('--' + flag, type=int, required=True)
    for flag, default in [
        ('base-ms', 60000),
        ('increment-ms', 600),
        ('max-plies', 2000),
        ('wall-ms', 1452000),
    ]:
        play_cmd.add_argument('--' + flag, type=int, default=default)
    summary = commands.add_parser('summary')
    summary.add_argument('game_results', type=Path, nargs='+')
    opts = parser.parse_args()
    if opts.command == 'order':
        print(
            json.dumps(
                ordering(
                    read_panel(opts.panel),
                    opts.model.read_bytes(),
                    *refit.classical_table(opts.study_binary),
                    np.load(opts.training_keys),
                )
            )
        )
    elif opts.command == 'play':
        print(json.dumps(play(opts)))
    else:
        print(
            json.dumps(paired_scores([g for path in opts.game_results for g in json.loads(path.read_text())]))
        )
