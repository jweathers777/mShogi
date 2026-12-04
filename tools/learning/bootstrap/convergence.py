"""Continue the frozen Chess model on its original corpus and monitor quantized family loss."""

import math
from pathlib import Path

import torch
from torch.nn import functional as F

from tools.experiments.core import decode, digest, encode, file_hash
from tools.learning import assets, lifecycle, network, trainer

PREFIX = 'convergence-v1'
DATASET = '46a000109b9bf46b0a48164873cac1d7efb8cdaf036f91d1264a5341407cf3c3'
MONITOR = '9ac677d7bc5a2933282090e895f90b475ffce7ee7080220f7451b5f516545515'
SOURCE = 'd796347d30308a55ce3edd445125fae6dfb187ff918c6ecc62eb02e87e323fc4'
MODEL = 'd005cdbe3b3a2b5de74cf9a73f550aeb4d494860426e76e1a8ff434cd0cddbb8'
RATES = (0.0003, 0.0001, 0.00003)
BLOCK = 20


def protected_lineage(root, identity, parts, remote):
    """Fetch only the explicitly requested non-test shards into an isolated scratch directory."""
    if not set(parts) <= {'train', 'validation'}:
        raise ValueError('continuation accepts only train and validation shards')
    seen = {}

    def visit(key):
        if key in seen:
            return
        raw = remote.get(f'{key}/manifest.json')
        manifest = assets.checked_manifest(raw, key)
        for parent in manifest['parents']:
            visit(parent)
        folder = root / key
        folder.mkdir(parents=True, exist_ok=True)
        for part in parts:
            for shard in manifest['shards'][part]:
                data = remote.get(f"{key}/{shard['name']}")
                if len(data) != shard['bytes'] or digest(data) != shard['sha256']:
                    raise ValueError('corrupt learning shard')
                (folder / shard['name']).write_bytes(data)
        (folder / 'manifest.json').write_bytes(raw)
        seen[key] = assets.Dataset(root, key)

    visit(identity)
    return list(seen.values())


def exported_scores(data, inputs):
    """An integer-exact sparse sum in float32; the integer output head uses int64."""
    rows, bias, head, output_bias = network.read_model(data)
    rows = torch.cat((rows.float(), torch.zeros(1, rows.shape[1])))
    scores = []
    for batch in inputs.split(1024):
        # At most 32 signed int16 rows, exactly representable throughout their sum.
        sums = F.embedding_bag(batch.reshape(-1, batch.shape[-1]).int(), rows, mode='sum')
        lanes = (sums + bias).clamp(0, network.FIRST_SCALE).long().reshape(len(batch), -1)
        total = lanes @ head + output_bias
        cp = total.sign() * ((total.abs() + network.OUTPUT_SCALE // 2) // network.OUTPUT_SCALE)
        scores.append(cp.clamp(-network.OUTPUT_LIMIT, network.OUTPUT_LIMIT))
    return torch.cat(scores)


def grouped(values, group, counts):
    return torch.bincount(group, weights=values.double(), minlength=len(counts)) / counts


class Monitor:
    def __init__(self, datasets, outcome_weight):
        self.inputs, self.targets = trainer.load_split(datasets, 'validation', outcome_weight)
        rows = [r for d in datasets for r in d.rows('validation')]
        families = {f: i for i, f in enumerate(sorted({r['family'] for r in rows}))}
        self.group = torch.tensor([families[r['family']] for r in rows])
        self.counts = torch.bincount(self.group)
        self.outcome = torch.tensor([r['result_to_move'] for r in rows], dtype=torch.float64)
        self.strata = {}
        for name, mask in (
            ('book', [r['game_id'].startswith('book-') for r in rows]),
            ('legal', [r['game_id'].startswith('legal-') for r in rows]),
            ('early', [len(r['inputs'][0]) > 24 for r in rows]),
            ('middle', [12 < len(r['inputs'][0]) <= 24 for r in rows]),
            ('late', [len(r['inputs'][0]) <= 12 for r in rows]),
        ):
            self.strata[name] = torch.tensor(mask)

    def evaluate(self, model):
        cp = exported_scores(network.export(model), self.inputs)
        p = trainer._soft_labels(cp.double())
        loss = (p - self.targets).square()
        family = grouped(loss, self.group, self.counts)
        outcome = grouped((p - self.outcome).square(), self.group, self.counts)
        return family, dict(mse=float(family.mean()), brier=float(outcome.mean()),
                            min_cp=int(cp.min()), max_cp=int(cp.max()),
                            strata={k: float(loss[m].mean()) for k, m in self.strata.items() if m.any()})


def restore(config, state):
    torch.set_num_threads(config['threads'])
    torch.use_deterministic_algorithms(True)
    model = network.make_network(config['width'], config['topology'])
    model.load_state_dict(state['model'])
    optimizer = torch.optim.Adam(model.parameters(), lr=config['learning_rate'], foreach=False)
    optimizer.load_state_dict(state['optimizer'])
    torch.set_rng_state(state['rng'])
    return model, optimizer


def train_epoch(config, state, model, optimizer, split, lr):
    if state['offset'] != 0:
        raise ValueError('linked campaign requires a complete epoch checkpoint')
    for group in optimizer.param_groups:
        group['lr'] = lr
    inputs, targets = split
    generator = torch.Generator().manual_seed(config['seed'] + state['epoch'])
    order = torch.randperm(len(targets), generator=generator)
    total = torch.zeros((), dtype=torch.float64)
    for indices in order.split(config['batch_size']):
        loss = trainer.update_batch(model, optimizer, inputs[indices], targets[indices])
        total += loss.double() * len(indices)
        state['step'] += 1
    state['epoch'] += 1
    state.update(model=model.state_dict(), optimizer=optimizer.state_dict(), rng=torch.get_rng_state())
    return float(total / len(targets))


def advance(lane, schedule, family):
    """Record the first and last five observations, and apply a rate decision once per block."""
    phase = schedule['position']
    if phase < 5:
        schedule['start'] = schedule.get('start', 0) + family
    if phase >= BLOCK - 5:
        schedule['end'] = schedule.get('end', 0) + family
    schedule['position'] += 1
    if schedule['position'] != BLOCK:
        return None
    diff = (schedule.pop('start') - schedule.pop('end')) / 5
    gain = float(diff.mean())
    se = float(diff.std()) / math.sqrt(len(diff))
    useful = gain > max(0.00005, se)
    schedule['weak'] = 0 if useful else schedule['weak'] + 1
    schedule['blocks'] += 1
    schedule['position'] = 0
    before = schedule['rate']
    if lane == 'trunk' and schedule['blocks'] == 2:
        schedule['done'] = 'fork'
    elif schedule['weak'] >= 2:
        if lane == 'scheduled' and before != RATES[-1]:
            schedule.update(rate=RATES[RATES.index(before) + 1], weak=0)
        else:
            schedule['done'] = 'plateau'
    return dict(gain=gain, family_se=se, useful=useful, rate=before, next_rate=schedule['rate'])


def bounded_latest(parent_epoch, through_epoch, steps_per_epoch, latest):
    if through_epoch <= parent_epoch:
        raise ValueError('the requested epoch bound must advance the linked checkpoint')
    return None if latest is None else min(latest, through_epoch * steps_per_epoch)


def run(store, cfg, work):
    lane, until = cfg['lane'], cfg['through_epoch']
    if lane not in ('trunk', 'constant', 'scheduled') or type(until) != int or until % BLOCK:
        raise ValueError('invalid continuation lane or epoch bound')
    tensors = lifecycle.store()
    remote = assets.cloud(network.GAME, network.PROFILE)
    data = protected_lineage(work / 'datasets', DATASET, ('train',), remote)
    validation = protected_lineage(work / 'datasets', MONITOR, ('validation',), remote)
    if data[-2].id != MONITOR:
        raise ValueError('original monitor is not the direct parent of the child')
    ref = dict(training_id=SOURCE, step=16580)
    if lane != 'trunk':
        ref = decode(store.get(f'{PREFIX}/trunk.json'))['last']
    previous, state = lifecycle.read_checkpoint(work, ref['training_id'], ref['step'], tensors)
    config = previous['config']
    spec = trainer.training_spec(config, data)
    if (spec['datasets'] != previous['datasets'] or spec['runtime'] != previous['runtime']
            or config['dataset'] != DATASET or config['validation_dataset'] != MONITOR
            or not config['defer_test']):
        raise ValueError('incompatible training runtime, corpus or source checkpoint')
    spec['continuation'] = dict(lane=lane, parent=ref, source=file_hash(Path(__file__)))
    identity = digest(encode(spec))
    latest = lifecycle.latest_checkpoint(work, identity, tensors)
    latest = bounded_latest(state['epoch'], until, math.ceil(848713 / config['batch_size']), latest)
    if latest is not None:
        checked, state = lifecycle.read_checkpoint(work, identity, latest, tensors)
        if checked != spec:
            raise ValueError('resumed specification changed')
    model, optimizer = restore(config, state)
    split = trainer.load_split(data, 'train', config['outcome_weight'])
    monitor = Monitor(validation, config['outcome_weight'])
    if len(split[1]) != 848713 or len(monitor.inputs) != 45618 or len(monitor.counts) != 1024:
        raise ValueError('unexpected training or shared validation coverage')
    if latest is None:
        if lane == 'trunk':
            if digest(network.export(model)) != MODEL or state['epoch'] != 20:
                raise ValueError('starting checkpoint does not reproduce the frozen child')
            _, metrics = monitor.evaluate(model)
            state.update(monitor_best=dict(**ref, mse=metrics['mse']), curves=[])
        elif state['schedule']['done'] != 'fork' or state['epoch'] != 60:
            raise ValueError('branch requires the completed shared trunk')
        state['schedule'] = dict(position=0, blocks=0, weak=0, done=None,
                                 rate=RATES[0] if lane == 'scheduled' else config['learning_rate'])
    schedule = state['schedule']
    while state['epoch'] < until and not schedule['done']:
        rate = schedule['rate']
        train_mse = train_epoch(config, state, model, optimizer, split, rate)
        family, metrics = monitor.evaluate(model)
        block = advance(lane, schedule, family)
        metrics.update(epoch=state['epoch'], step=state['step'], rate=rate, train_mse=train_mse)
        if block:
            metrics['block'] = block
        state['curves'].append(metrics)
        if metrics['mse'] < state['monitor_best']['mse']:
            state['monitor_best'] = dict(training_id=identity, step=state['step'], mse=metrics['mse'])
        lifecycle.save_checkpoint(work, spec, state, tensors)
        if block:
            print(encode(dict(lane=lane, **metrics)).decode(), flush=True)
    result = dict(lane=lane, last=dict(training_id=identity, step=state['step']),
                  parent=ref, best=state['monitor_best'], epoch=state['epoch'],
                  reason=schedule['done'] or 'allocation-limit', curves=state['curves'])
    key = f'{PREFIX}/{lane}' + ('' if schedule['done'] else f'-through-{until}')
    assets.put(store, key+'.json', encode(result))
    return {k:v for k,v in result.items() if k != 'curves'}
