"""Repeat the small local reproduction with native binaries and two CPU threads or fewer."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import numpy as np

from . import msh13512 as fit, msh13512_analysis as analysis, msh13512_screen as screen


def collect_roots(histories, held, binary):
    result = []
    for family in np.unique(held['line']):
        game = histories[family]
        record = game['record']
        n = len(game['searches'])
        for phase, fraction in [('early', 0.1), ('middle', 0.5)]:
            end = len(record['events']) - n + int(fraction * n)
            position = dict(record, events=record['events'][:end])
            request = json.dumps(dict(record=position, children=True)).encode()
            info = json.loads(subprocess.check_output([binary, 'classical'], input=request))
            result.append(dict(family=int(family), phase=phase, info=info, record=position))
    return result


def run(out, binaries):
    out.mkdir(parents=True, exist_ok=False)
    producer = binaries / 'selfplay'
    opens, shard, histories = (out / n for n in ('openings.jsonl', 'smoke.shard', 'histories.jsonl'))
    opens.write_bytes(subprocess.check_output([producer, '--chu-openings', '24', '135212']))
    subprocess.run(
        [
            producer,
            opens,
            shard,
            '--game',
            'chu',
            '--games',
            '0..16',
            '--nodes',
            '2000',
            '--threads',
            '2',
            '--max-plies',
            '2000',
            '--histories',
            histories,
        ],
        check=True,
    )
    fits = []
    args = SimpleNamespace(
        threads=1,
        shard=shard,
        bin_dir=binaries,
        seed=fit.SEEDS[0],
        steps=96,
        batch=32,
        width=64,
        arm='controls',
        output=out / 'controls',
    )
    fit.execute(args)
    keys = np.load(args.output / 'training-keys.npy')
    _, _, valid = fit.local_fold(shard)
    table, tempo = fit.classical_table(binaries / 'chu_study')
    roots = collect_roots(
        [json.loads(l) for l in histories.read_bytes().splitlines()], valid, binaries / 'chu_study'
    )
    (out / 'siblings.json').write_text(json.dumps(dict(roots=roots)))
    ordering = {}
    models = out / 'match-models'
    models.mkdir()
    for args.seed in fit.SEEDS:
        for args.arm in fit.ARMS:
            args.output = out / f'{args.seed}-{args.arm}'
            fit.execute(args)
            data = json.loads((args.output / 'result.json').read_text())
            fits.append(data)
            if args.arm in ('logit-shared-huber', 'cp-local-blend') and args.seed == fit.SEEDS[0]:
                path = args.output / 'models' / (data['model'] + '.nnue')
                shutil.copyfile(path, models / path.name)
                ordering[args.arm] = screen.ordering(roots, path.read_bytes(), table, tempo, keys)
    (out / 'contrasts.json').write_text(json.dumps(analysis.compare(fits)))
    (out / 'ordering.json').write_text(json.dumps(ordering))
    ids = {x['arm']: x['model'] for x in fits if x['seed'] == fit.SEEDS[0]}
    games = screen.play(
        SimpleNamespace(
            bank=opens,
            output=out / 'play',
            models=models,
            binary=binaries / 'chu_learned_match',
            candidate=ids['logit-shared-huber'],
            opponent=ids['cp-local-blend'],
            first=16,
            end=18,
            base_ms=3000,
            increment_ms=30,
            max_plies=2000,
            wall_ms=72600,
        )
    )
    (out / 'games.json').write_text(json.dumps(games))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path, help='new directory under runs/')
    p.add_argument('bin_dir', type=Path)
    opt = p.parse_args()
    run(opt.output, opt.bin_dir)
