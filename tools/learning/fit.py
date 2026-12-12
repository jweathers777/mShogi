"""Train the generic template on packed self-play shards and export v2 models.

`python -m tools.learning.fit CONFIG.json OUT_DIR [--resume]`

The configuration names the shards, the number of positions (a prefix in
game order), the architecture and the optimizer. Games whose number hashes
to 0 modulo `validation_modulus` are held out for validation. Each epoch
writes a checkpoint and a v2 export; `fit.json` records the history, the
selected epoch (lowest validation loss) and the throughput.
"""
import argparse
import json
import math
import platform
import time
from pathlib import Path

import numpy as np
import torch

from tools.experiments.core import digest, file_hash
from . import chess_template, shards, shogi_template, template

MAPS = {feature: game for game in (chess_template, shogi_template) for feature in game.ROYAL_BUCKETS}

LOG_ODDS_PER_CP = math.log(10) * 0.95 / 400
DEFAULTS = dict(positions=None, seed=1, batch_size=16384, epochs=10, learning_rate=0.001,
                final_learning_rate=0.0001, outcome_weight=0.25, score_scale=1.0,
                validation_modulus=64, validation_unit='game', validation_shards=None, threads=None, device='cpu', initialize_from=None,
                feature_map=chess_template.PIECE_SQUARE, activation='crelu', output_buckets=1,
                bypass=False)
REQUIRED = {'shards', 'width'}


def configuration(raw):
    if not REQUIRED <= raw.keys() or raw.keys() - REQUIRED - DEFAULTS.keys():
        raise ValueError(f'configuration needs {sorted(REQUIRED)}; unknown fields are errors')
    config = DEFAULTS | raw
    if config['validation_unit'] not in ('game', 'line'):
        raise ValueError('validation unit must be game or line')
    if config['feature_map'] not in MAPS:
        raise ValueError('unknown feature map')
    if not (0 <= config['outcome_weight'] <= 1
            and 0 < config['final_learning_rate'] <= config['learning_rate']
            and config['epochs'] >= 1 and config['batch_size'] >= 1 and config['score_scale'] > 0):
        raise ValueError('invalid optimizer settings')
    return config


def held_out(games, modulus):
    """Games whose SplitMix64 hash is 0 modulo `modulus`."""
    z = games.astype(np.uint64) + np.uint64(0x9E3779B97F4A7C15)
    z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return (z ^ (z >> np.uint64(31))) % np.uint64(modulus) == 0


def split(records, modulus, unit='game'):
    """Training and validation records. Training drops every position that
    also occurs in a validation game, so that repeated games cannot leak."""
    validation = held_out(records[unit], modulus)
    train, valid = records[~validation], records[validation]
    if not len(valid) or not len(train):
        raise ValueError('the dataset is too small for a validation split')
    keep = ~np.isin(shards.keys(train), np.unique(shards.keys(valid)))
    return train[keep], valid, int((~keep).sum())


def tensors(records, config):
    inputs, buckets = shards.inputs(records, config['feature_map'], config['output_buckets'])
    scores = torch.from_numpy(records['score'].astype(np.float32))
    results = torch.from_numpy(records['result'].astype(np.float32) / 2)
    target = ((1 - config['outcome_weight']) * (scores * LOG_ODDS_PER_CP).sigmoid()
              + config['outcome_weight'] * results)
    return torch.from_numpy(inputs), torch.from_numpy(buckets), target


def loss(model, batch, config, device):
    inputs, buckets, target = (t.to(device) for t in batch)
    predicted = (model(inputs, buckets) * LOG_ODDS_PER_CP * config['score_scale']).sigmoid()
    return (predicted - target).square()


@torch.no_grad()
def validate(model, records, config, device):
    total = 0.0
    for start in range(0, len(records), config['batch_size']):
        batch = tensors(records[start:start + config['batch_size']], config)
        total += float(loss(model, batch, config, device).sum(dtype=torch.float64))
    return total / len(records)


@torch.no_grad()
def initialize(model, data):
    """Copy an exported model into a model with the same feature map and the
    same or a larger size. Extra lanes get zero head weights, extra buckets
    copy the source, and a new bypass starts at zero. With the same
    activation the start gives the source's exact scores; a source that the
    new model's weight limits would change is rejected."""
    shape, profile, feature_map, parts = template.decode(data)
    if (profile, shape['inputs'], feature_map) != (model.profile, model.inputs, model.feature_map):
        raise ValueError('initial model has another game or feature map')
    if (shape['width'] > model.width or shape['royal_buckets'] > model.royal_buckets
            or shape['output_buckets'] > model.output_buckets
            or (shape['bypass'] and not model.has_bypass)):
        raise ValueError('initial model is larger than the new model')
    first, head_limit, bypass_limit = model.limits()
    scale = template.FIRST_SCALE
    if (max(abs(parts['rows']).max(), abs(parts['bias']).max()) / scale > first
            or abs(parts['head']).max() / template.HEAD_SCALE > head_limit
            or (shape['bypass'] and abs(parts['bypass']).max() / template.BYPASS_SCALE > bypass_limit)):
        raise ValueError('initial model exceeds the weight limits of the new model')
    w = shape['width']
    rows = torch.tensor(parts['rows'], dtype=torch.float32).reshape(-1, model.inputs, w) / scale
    for bucket in range(model.royal_buckets):
        source = rows[bucket % shape['royal_buckets']]
        model.rows.weight[bucket * model.inputs:(bucket + 1) * model.inputs, :w] = source
    model.bias[:w] = torch.tensor(parts['bias'], dtype=torch.float32) / scale
    head = torch.tensor(parts['head'], dtype=torch.float32).reshape(-1, 2, w) / template.HEAD_SCALE
    model.head.zero_()
    divisor = scale ** (2 if shape['activation'] == 'screlu' else 1) * template.HEAD_SCALE
    for bucket in range(model.output_buckets):
        source = bucket % shape['output_buckets']
        model.head[bucket, :w] = head[source, 0]
        model.head[bucket, model.width:model.width + w] = head[source, 1]
        model.head_bias[bucket] = float(parts['head_bias'][source]) / divisor
    if model.bypass is not None:
        model.bypass.weight.zero_()
        if shape['bypass']:
            bypass = torch.tensor(parts['bypass'], dtype=torch.float32).reshape(
                -1, model.inputs, shape['output_buckets'])
            for bucket in range(model.royal_buckets):
                for out in range(model.output_buckets):
                    model.bypass.weight[bucket * model.inputs:(bucket + 1) * model.inputs, out] = (
                        bypass[bucket % shape['royal_buckets'], :, out % shape['output_buckets']]
                        / template.BYPASS_SCALE)


def fit(raw, out, resume=False):
    started_fit = time.monotonic()
    config = configuration(raw)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    device = torch.device(config['device'])
    if config['threads']:
        torch.set_num_threads(config['threads'])
    if device.type == 'cpu':
        torch.use_deterministic_algorithms(True)
    torch.manual_seed(config['seed'])
    headers, records = shards.dataset(config['shards'], config['positions'])
    game = MAPS[config['feature_map']]
    if not headers or headers[0]['profile'] != game.PROFILE:
        raise ValueError('feature map does not match the dataset rules profile')
    if config['validation_shards']:
        _, valid = shards.dataset(config['validation_shards'])
        if not len(records) or not len(valid):
            raise ValueError('both original partitions need records')
        if np.intersect1d(records['line'], valid['line']).size:
            raise ValueError('training and validation share an original family')
        if np.isin(shards.keys(records), np.unique(shards.keys(valid))).any():
            raise ValueError('training and validation share an input')
        train, dropped = records, 0
    else:
        train, valid, dropped = split(records, config['validation_modulus'], config['validation_unit'])
    # Worker paths are temporary. Ordered contents identify the same inputs on resume.
    settings = {k: v for k, v in config.items() if k not in ('shards', 'validation_shards')}
    if settings['initialize_from']:
        settings['initialize_from'] = file_hash(Path(settings['initialize_from']))
    spec = dict(config=settings, shards=[file_hash(Path(p)) for p in config['shards']],
                validation_shards=[file_hash(Path(p)) for p in (config['validation_shards'] or [])],
                positions=len(records), train=len(train), validation=len(valid),
                dropped_as_validation_duplicates=dropped,
                source_sha256={n: file_hash(Path(__file__).parent / n)
                               for n in ('fit.py', 'shards.py', 'template.py', Path(game.__file__).name)},
                runtime=dict(python=platform.python_version(), machine=platform.machine(),
                             torch=str(torch.__version__), device=str(device),
                             threads=torch.get_num_threads()))
    model = game.make(config['width'], config['feature_map'],
                                activation=config['activation'],
                                output_buckets=config['output_buckets'], bypass=config['bypass'])
    if config['initialize_from']:
        initialize(model, Path(config['initialize_from']).read_bytes())
    model.constrain()
    model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config['learning_rate'])
    steps_per_epoch = math.ceil(len(train) / config['batch_size'])
    total = steps_per_epoch * config['epochs']
    decay = math.log(config['final_learning_rate'] / config['learning_rate'])
    state = dict(epoch=0, history=[])
    latest = out / 'latest.pt'
    if resume and latest.exists():
        saved = torch.load(latest, weights_only=False)
        if saved['spec'] != spec:
            raise ValueError('checkpoint was made with another configuration')
        model.load_state_dict(saved['model'])
        optimizer.load_state_dict(saved['optimizer'])
        state = saved['state']
    elif latest.exists():
        raise ValueError('output already has a checkpoint; pass --resume')
    if state['epoch'] == 0:
        state['history'].append(dict(epoch=0, validation_loss=validate(model, valid, config, device)))
    while state['epoch'] < config['epochs']:
        epoch = state['epoch']
        order = np.random.default_rng([config['seed'], epoch]).permutation(len(train))
        started, seen = time.monotonic(), 0
        model.train()
        for step in range(steps_per_epoch):
            fraction = (epoch * steps_per_epoch + step) / total
            for group in optimizer.param_groups:
                group['lr'] = config['learning_rate'] * math.exp(decay * fraction)
            batch = tensors(train[np.sort(order[step * config['batch_size']:
                                                 (step + 1) * config['batch_size']])], config)
            optimizer.zero_grad(set_to_none=True)
            loss(model, batch, config, device).mean().backward()
            optimizer.step()
            model.constrain()
            seen += len(batch[2])
        seconds = time.monotonic() - started
        model.eval()
        state['epoch'] += 1
        data = template.export(model.cpu())
        model.to(device)
        name = f'epoch-{state["epoch"]:03d}-{digest(data)}.nnue'
        (out / name).write_bytes(data)
        state['history'].append(dict(epoch=state['epoch'], model=name, seconds=seconds,
                                     samples_per_second=seen / seconds,
                                     validation_loss=validate(model, valid, config, device),
                                     elapsed_seconds=time.monotonic() - started_fit))
        torch.save(dict(spec=spec, model=model.state_dict(), optimizer=optimizer.state_dict(),
                        state=state), out / 'latest.tmp')
        (out / 'latest.tmp').replace(latest)
        print(json.dumps(state['history'][-1]), flush=True)
    best = min(state['history'][1:], key=lambda h: h['validation_loss'])
    report = dict(spec=spec, history=state['history'], selected=best,
                  data=shards.statistics(records, headers))
    (out / 'fit.json').write_text(json.dumps(report, indent=1))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config')
    parser.add_argument('out')
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    report = fit(json.loads(Path(args.config).read_text()), args.out, args.resume)
    print(json.dumps(report['selected']))


if __name__ == '__main__':
    main()
