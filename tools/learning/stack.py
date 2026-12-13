"""Google Cloud Batch operations of the generic learned stack.

- `speed`: fixed-work node rate of the classical evaluator, F1 and the first
  candidate architectures (random weights) on the job's machine.
- `generate`: one self-play shard per task, for consecutive game ranges.
- `fit`: train the template on a dataset prefix and keep every epoch export.

`python -m tools.learning.stack submit --job NAME --settings S.json --cloud C.json`
publishes the settings, submits the job and waits for it (see
`tools.learning.campaign.jobs`). Datasets and fits are learning assets under
`STORE`; task reports are run evidence.
"""
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

from tools.experiments.core import digest
from . import assets, chess_template, chu_template, fit as fitting, shogi_template, template
from .campaign import jobs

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


def speed(store, cfg, work, index):
    import torch
    torch.manual_seed(cfg.get('seed', 1))
    variant = cfg.get('game', 'chess')
    game = {'chess': chess_template, 'shogi': shogi_template, 'chu': chu_template}[variant]
    names = {'classical': 'classical'}
    shapes = {name: dict(shape, output_buckets=8, bypass=True) for name, shape in SPEED_MODELS.items()}
    if variant != 'chess':
        shapes = {name: dict(shape, feature_map=game.PIECE_SQUARE)
                  for name, shape in shapes.items() if name in ('A1', 'A2')}
        shapes = {'A0': dict(width=64, feature_map=game.PIECE_SQUARE, activation='crelu',
                             output_buckets=1, bypass=False), **shapes}
    else:
        names['F1'] = str(MODELS / f'{F1}.nnue')
    if 'fitted_models' in cfg:
        shapes = {}
        for label, ref in cfg['fitted_models'].items():
            data = store.get(ref['key'])
            identity = digest(data)
            if identity != ref['sha256']:
                raise ValueError(f'fitted model {label} differs from its export')
            path = work / f'{identity}.nnue'
            path.write_bytes(data)
            names[label] = str(path)
    for name, shape in shapes.items():
        model = game.make(**shape)
        with torch.no_grad():
            model.bias.fill_(0.3)
            model.head.mul_(0.2)
            if model.bypass is not None:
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
        command = [str(ENGINES / 'learned_speed'), *([f'--{variant}'] if variant != 'chess' else []), str(cfg['nodes'])]
        if variant == 'chu':
            # A separate process gives each evaluator its own memory high-water mark.
            for name, path in names.items():
                with (work / 'speed.json').open('w+') as output:
                    with subprocess.Popen(command + [path], stdout=output) as child:
                        _, status, usage = os.wait4(child.pid, 0)
                        child.returncode = os.waitstatus_to_exitcode(status)
                        if child.returncode:
                            raise subprocess.CalledProcessError(child.returncode, child.args)
                    output.seek(0)
                    row = json.load(output)
                peak = usage.ru_maxrss // 1024 if sys.platform == 'darwin' else usage.ru_maxrss
                rows.append(dict(row, name=name, repeat=repeat, peak_rss_kib=peak))
            continue
        out = subprocess.run(command + list(names.values()), check=True, capture_output=True, text=True).stdout
        for name, line in zip(names, out.splitlines(), strict=True):
            rows.append(dict(json.loads(line), name=name, repeat=repeat))
    return dict(cpu=cpu(), threads=1, nodes=cfg['nodes'], rows=rows)


def play_shard(store, cfg, work, first, end, histories=None):
    openings = work / 'openings.jsonl'
    raw = store.get(cfg['openings']['key'])
    if digest(raw) != cfg['openings']['sha256']:
        raise ValueError('opening catalog checksum mismatch')
    openings.write_bytes(raw)
    shard = work / 'shard.bin'
    command = [str(ENGINES / 'selfplay'), str(openings), str(shard), '--games', f'{first}..{end}',
               '--nodes', str(cfg['nodes']), '--random-plies', str(cfg['random_plies']),
               '--seed', str(cfg['seed'])]
    if 'game' in cfg:
        command += ['--game', cfg['game']]
    if 'max_plies' in cfg:
        command += ['--max-plies', str(cfg['max_plies'])]
    if cfg['model'] is not None:
        command += ['--model', str(MODELS / f"{cfg['model']}.nnue")]
    if histories is not None:
        command += ['--histories', str(histories)]
    summary = json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)
    return shard, summary


def generate(store, cfg, work, index):
    first, end = games(cfg, index)
    shard, summary = play_shard(store, cfg, work, first, end)
    shard_number = cfg.get('first_shard', 0) + index
    key = f"datasets/{cfg['dataset']}/shard-{shard_number:05d}.bin"
    data = shard.read_bytes()
    assets.put(store, key, data)
    return dict(summary, key=key, sha256=digest(data), cpu=cpu())


def native_parity(data, model_dir, engine):
    """Check each export in the production Chess shell, above the fallback."""
    identity = digest(data)
    shape, profile, feature_map, _ = template.decode(data)
    model_dir.mkdir(exist_ok=True)
    (model_dir / f'{identity}.nnue').write_bytes(data)
    if profile == chu_template.PROFILE:
        import numpy as np
        command = [str(engine.with_name('learned_speed')), '--chu', '--eval',
                   str(model_dir / f'{identity}.nnue')]
        samples = [json.loads(line) for line in subprocess.check_output(command, text=True).splitlines()]
        records = np.concatenate([chu_template.from_native(sample) for sample in samples])
        rows, buckets = chu_template.inputs(records, feature_map, shape['output_buckets'])
        cases = [(a[a < shape['inputs']].tolist(), b[b < shape['inputs']].tolist(), int(bucket))
                 for (a, b), bucket in zip(rows, buckets, strict=True)]
        if [s['score'] for s in samples] != template.integer_scores(data, cases):
            raise ValueError(f'export {identity} differs from native Chu evaluation')
        return len(samples)
    if profile == shogi_template.PROFILE:
        import numpy as np
        records = np.concatenate([shogi_template.from_sfen(sfen) for sfen in shogi_template.FIXTURES])
        rows, buckets = shogi_template.inputs(records, feature_map, shape['output_buckets'])
        cases = [(a[a < shape['inputs']].tolist(), b[b < shape['inputs']].tolist(), int(bucket))
                 for (a, b), bucket in zip(rows, buckets, strict=True)]
        result = subprocess.run([str(engine.with_name('learned_speed')), '--shogi', '--eval',
                                 str(model_dir / f'{identity}.nnue'), *shogi_template.FIXTURES],
                                check=True, capture_output=True, text=True)
        if list(map(int, result.stdout.splitlines())) != template.integer_scores(data, cases):
            raise ValueError(f'export {identity} differs from native Shogi evaluation')
        return len(cases)
    commands = [f'evaluator {identity}']
    cases = []
    for fen in chess_template.FIXTURE_FENS:
        inputs, bucket = chess_template.encode_fen(fen, feature_map, shape['output_buckets'])
        if len(inputs[0]) > 5:
            commands.extend((f'position fen {fen}', 'eval'))
            cases.append((*inputs, bucket))
    result = subprocess.run([str(engine), '--game', 'chess', 'shell'],
                            input='\n'.join(commands + ['quit']) + '\n',
                            env=dict(os.environ, MSHOGI_MODEL_DIR=str(model_dir.resolve())),
                            text=True, capture_output=True, check=True)
    scores = [int(line.split()[1]) for line in result.stdout.splitlines()
              if line.startswith('eval ') and line.endswith(identity)]
    if not cases or scores != template.integer_scores(data, cases):
        raise ValueError(f'export {identity} differs from native Chess evaluation')
    return len(cases)


def fit(store, cfg, work, index):
    if cfg['tasks'] != 1:
        raise ValueError('a fit is one task')
    started = time.monotonic()
    config = dict(cfg['config'])
    for part in ('shards', 'validation_shards'):
        if part in cfg:
            config[part] = []
            for i, key in enumerate(cfg[part]):
                path = work / f'{part}-{i:05d}.bin'
                path.write_bytes(store.get(key))
                config[part].append(str(path))
    out = work / 'fit'
    download_seconds = time.monotonic() - started
    report = fitting.fit(config, out)
    parity = {}
    for path in sorted(out.iterdir()):
        if path.suffix in ('.nnue', '.json', '.pt'):
            data = path.read_bytes()
            if path.suffix == '.nnue':
                parity[path.name] = native_parity(data, work / 'models', ENGINES / 'mshogi')
            assets.put(store, f"fits/{cfg['name']}/{path.name}", data)
    return dict(selected=report['selected'], history=report['history'], cpu=cpu(),
                download_seconds=download_seconds, elapsed_seconds=time.monotonic() - started,
                selected_seconds=download_seconds + report['selected']['elapsed_seconds'],
                parity_positions=parity, data=report['data'])


OPERATIONS = dict(speed=speed, generate=generate, fit=fit)

if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
