"""Google Cloud Batch operations of the generic learned stack.

- `speed`: fixed-work node rate of the classical evaluator, F1 and the first
  candidate architectures (random weights) on the job's machine.
- `generate`: one self-play shard per task, for consecutive game ranges.
- `fit`: train the template on a dataset prefix and keep every epoch export.

`python -m tools.learning.stack submit --job NAME --settings S.json --cloud C.json`
publishes the settings, submits the job and waits for it. Datasets and fits
are learning assets under `STORE`; speed reports are run evidence.
"""
import argparse
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import GCSStore
from . import assets, chess_template, fit as fitting
from .train import worker_settings

STORE = assets.BUCKET + '/chess/mshogi.chess.match.v1/stack-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-306'
APPROVAL = 'doc-2 revision 2, first tranche (US$80), approved by John on 2026-12-10'
ENGINES = Path('/opt/engines')
MODELS = Path('/opt/mshogi/models')
F1 = 'b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc'
SPEED_MODELS = {
    'A1': dict(width=128, feature_map=chess_template.PIECE_SQUARE, activation='crelu'),
    'A2': dict(width=256, feature_map=chess_template.PIECE_SQUARE, activation='screlu'),
    'A2-king': dict(width=256, feature_map=chess_template.KING_MIRROR_4, activation='screlu'),
}


def games(cfg, index):
    """Game range of one generation task."""
    first = cfg['first_game'] + index * cfg['games_per_task']
    return first, first + cfg['games_per_task']


def cpu():
    try:
        for line in Path('/proc/cpuinfo').read_text().splitlines():
            if line.startswith('model name'):
                return line.split(':', 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def speed(cfg, work):
    import torch
    torch.manual_seed(cfg.get('seed', 1))
    names = {'classical': 'classical', 'F1': str(MODELS / f'{F1}.nnue')}
    for name, shape in SPEED_MODELS.items():
        model = chess_template.make(shape['width'], shape['feature_map'],
                                    activation=shape['activation'], output_buckets=8, bypass=True)
        with torch.no_grad():
            model.bias.fill_(0.3)
            model.head.mul_(0.2)
            model.bypass.weight.normal_(0, 50)
            model.bypass.weight[model.pad].zero_()
        model.constrain()
        from . import template
        data = template.export(model)
        path = work / f'{digest(data)}.nnue'
        path.write_bytes(data)
        names[name] = str(path)
    rows = []
    for repeat in range(cfg['repeats']):
        out = subprocess.run([str(ENGINES / 'learned_speed'), str(cfg['nodes']), *names.values()],
                             check=True, capture_output=True, text=True).stdout
        for name, line in zip(names, out.splitlines(), strict=True):
            rows.append(dict(json.loads(line), name=name, repeat=repeat))
    return dict(cpu=cpu(), threads=1, nodes=cfg['nodes'], rows=rows)


def generate(store, cfg, index, work):
    openings = work / 'openings.jsonl'
    raw = store.get(cfg['openings']['key'])
    if digest(raw) != cfg['openings']['sha256']:
        raise ValueError('opening catalog checksum mismatch')
    openings.write_bytes(raw)
    first, end = games(cfg, index)
    shard = work / 'shard.bin'
    command = [str(ENGINES / 'selfplay'), str(openings), str(shard), '--games', f'{first}..{end}',
               '--nodes', str(cfg['nodes']), '--random-plies', str(cfg['random_plies']),
               '--seed', str(cfg['seed'])]
    if cfg['model'] is not None:
        command += ['--model', str(MODELS / f"{cfg['model']}.nnue")]
    summary = json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)
    key = f"datasets/{cfg['dataset']}/shard-{index:05d}.bin"
    data = shard.read_bytes()
    assets.put(store, key, data)
    return dict(summary, key=key, sha256=digest(data), cpu=cpu())


def fit(store, cfg, work):
    shards = []
    for i, key in enumerate(cfg['shards']):
        path = work / f'shard-{i:05d}.bin'
        path.write_bytes(store.get(key))
        shards.append(str(path))
    out = work / 'fit'
    report = fitting.fit(dict(cfg['config'], shards=shards), out)
    for path in sorted(out.iterdir()):
        if path.suffix in ('.nnue', '.json'):
            assets.put(store, f"fits/{cfg['name']}/{path.name}", path.read_bytes())
    return dict(selected=report['selected'], history=report['history'], cpu=cpu())


def worker(manifest, sha256):
    cfg = worker_settings(manifest, sha256)
    if (cfg['store'], cfg['evidence'], cfg['approval']) != (STORE, EVIDENCE, APPROVAL):
        raise ValueError('stack campaign identity differs')
    index = int(os.environ.get('BATCH_TASK_INDEX', '0'))
    if not 0 <= index < cfg['tasks']:
        raise ValueError('invalid task index')
    store, evidence = GCSStore(STORE), GCSStore(EVIDENCE)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        if cfg['operation'] == 'speed':
            result = speed(cfg, work)
        elif cfg['operation'] == 'generate':
            result = generate(store, cfg, index, work)
        elif cfg['operation'] == 'fit' and cfg['tasks'] == 1:
            result = fit(store, cfg, work)
        else:
            raise ValueError('unknown operation')
    assets.put(evidence, f"{cfg['job']}/task-{index:05d}.json", encode(result))
    print(encode(result).decode(), flush=True)


def submit(name, settings, cloud):
    from tools.learning.iteration import batch
    import sys
    program = sys.modules[__name__]
    settings = dict(settings, job=name)
    return batch.submit(GCSStore(STORE), name, settings, cloud, program=program,
                        worker='tools.learning.stack')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest')
    parser.add_argument('--sha256')
    sub = parser.add_subparsers(dest='action')
    launch = sub.add_parser('submit')
    launch.add_argument('--job', required=True)
    launch.add_argument('--settings', type=Path, required=True)
    launch.add_argument('--cloud', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'submit':
        result = submit(args.job, decode(args.settings.read_bytes()), decode(args.cloud.read_bytes()))
        print(encode(result).decode())
        if result['state'] != 'SUCCEEDED':
            raise SystemExit(1)
    else:
        worker(args.manifest, args.sha256)


if __name__ == '__main__':
    main()
