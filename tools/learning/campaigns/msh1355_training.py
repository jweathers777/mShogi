"""Continuation, matched architecture, objective, and family-exposure experiments on existing Chu data."""

import io
import math
import time
from pathlib import Path

import numpy as np
import torch

from tools.experiments import gcp
from tools.experiments.core import digest, encode
from tools.learning import assets, chu_template as chu, fit, shards, stack, template
from tools.learning.campaign import objects
from . import msh1352 as pilot, msh1355 as study
from .msh1355_audit import checked, local_shards
from .msh1355_width import checkpoint, restore

BLOCK = 15625
WIDTHS = (64, 128, 256, 512, 1024)
COMPONENTS = ('plain', 'bypass', 'squared', 'phase', 'score-only', 'head-rate', 'linear')
SLOPE = 0.0010905435065349223


def arm(width=64, change='plain', source='fold', seed=1352, schedule='continue'):
    return dict(width=width, change=change, source=source, seed=seed, schedule=schedule)


def arm_id(spec):
    return '-'.join(str(spec[k]) for k in ('source', 'width', 'change', 'schedule', 'seed'))


def groups():
    # Keep one fit per CPU. The four groups balance the measured width timings.
    return [
        [
            arm(1024, source='original'),
            arm(512, source='original', schedule='restart'),
            arm(change='phase'),
            arm(source='quarter'),
            arm(128),
        ],
        [
            arm(512, source='original'),
            arm(1024, source='original', schedule='restart'),
            arm(256, source='original'),
            arm(change='squared'),
            arm(source='half'),
            arm(source='matched-deep'),
        ],
        [
            arm(128, source='original'),
            arm(128, source='original', schedule='restart'),
            arm(256, source='original', schedule='restart'),
            arm(source='original'),
            arm(source='original', schedule='restart'),
            arm(change='bypass'),
            arm(change='head-rate'),
            arm(source='balanced'),
            arm(source='matched-shallow'),
        ],
        [arm(), arm(change='linear'), arm(change='score-only'), arm(256), arm(512), arm(1024)],
    ]


def cap_per_family(rows, cap):
    # Uniformly spaced rows cover the family's whole history without using labels.
    order = np.argsort(rows['line'], kind='stable')
    _, counts = np.unique(rows['line'][order], return_counts=True)
    offsets = np.cumsum(counts) - counts
    indices = np.concatenate(
        [
            order[start + np.linspace(0, count - 1, min(count, cap), dtype=int)]
            for start, count in zip(offsets, counts, strict=True)
        ]
    )
    return rows[indices]


class Data:
    def __init__(self, source, work):
        self.pilot = source
        self.work = work
        self.full_fit = objects.get(source, 'fits/full/fit.json')
        self.rows = {}
        for name in ('full', 'deep', 'validation'):
            ref = (
                self.full_fit['validation_shards']
                if name == 'validation'
                else objects.get(source, f'fits/{name}/fit.json')['shards']
            )
            self.rows[name] = shards.dataset(local_shards(source, ref, work, name))[1]
        # Hold entire training families for model/schedule decisions. Protect the
        # exact mover-relative input, including rotation and Lion rights, across arms.
        primary = self.rows['full']
        held = fit.held_out(primary['line'], 16)
        self.held = primary[held]
        protect = np.unique(np.concatenate([shards.keys(self.held), shards.keys(self.rows['validation'])]))
        self.pool = {}
        for kind in ('full', 'deep'):
            rows = self.rows[kind]
            self.pool[kind] = rows[(~fit.held_out(rows['line'], 16)) & (~np.isin(shards.keys(rows), protect))]
        self.family_order = np.random.default_rng(1355001).permutation(np.unique(self.pool['full']['line']))
        self.internal_panel = cap_per_family(self.held, 128)
        self.pilot_panel = self.rows['validation']
        self.common = np.intersect1d(
            np.unique(self.pool['full']['line']), np.unique(self.pool['deep']['line']), return_indices=False
        )
        self.matched = {}
        for kind in ('full', 'deep'):
            rows = self.pool[kind]
            selected = rows[np.isin(rows['line'], self.common)]
            self.matched[kind] = np.split(
                selected[np.argsort(selected['line'], kind='stable')],
                np.cumsum(np.unique(selected['line'], return_counts=True)[1])[:-1],
            )

    def training(self, source):
        if source == 'original':
            return self.rows['full']
        if source in ('matched-shallow', 'matched-deep'):
            use = 0 if source == 'matched-shallow' else 1
            sampled = []
            for a, b in zip(self.matched['full'], self.matched['deep'], strict=True):
                rows = (a, b)[use]
                sampled.append(rows[np.linspace(0, len(rows) - 1, min(len(a), len(b)), dtype=int)])
            return np.concatenate(sampled)
        if source in ('quarter', 'half'):
            divisor = 4 if source == 'quarter' else 2
            keep = self.family_order[: len(self.family_order) // divisor]
            return self.pool['full'][np.isin(self.pool['full']['line'], keep)]
        return self.pool['full']


class Batches:
    def __init__(self, records, spec):
        self.records = records
        self.seed = spec['seed']
        self.balanced = spec['source'] in ('quarter', 'half', 'balanced', 'matched-shallow', 'matched-deep')
        self.length = math.ceil(len(records) / 1024)
        self.epoch = -1
        self.sorted = np.argsort(records['line'], kind='stable')
        _, self.count = np.unique(records['line'], return_counts=True)
        self.offset = np.cumsum(self.count) - self.count

    def batch(self, step):
        epoch, i = divmod(step, self.length)
        if epoch != self.epoch:
            rng = np.random.default_rng([self.seed, epoch])
            size = self.length * 1024
            if self.balanced:
                families = rng.integers(len(self.count), size=size)
                self.order = self.sorted[self.offset[families] + rng.integers(self.count[families])]
            else:
                self.order = np.resize(rng.permutation(len(self.records)), size)
            self.epoch = epoch
        return self.records[np.sort(self.order[i * 1024 : (i + 1) * 1024])]


def metrics(pred, rows):
    teacher = rows['score'].astype(float)
    outcome = rows['result'].astype(float) / 2
    p = 1 / (1 + np.exp(-pred * SLOPE))
    target = 0.75 / (1 + np.exp(-teacher * SLOPE)) + 0.25 * outcome
    mae = np.abs(pred - teacher)
    objective = (p - target) ** 2

    def series(v):
        return dict(
            n=len(v),
            mae=float(mae[v].mean()),
            target_mse=float(objective[v].mean()),
            outcome_brier=float(((p[v] - outcome[v]) ** 2).mean()),
            mean_pred=float(pred[v].mean()),
            mean_cp=float(teacher[v].mean()),
        )

    def bins(values):
        return {str(k): series(np.flatnonzero(values == k)) for k in np.unique(values)}

    return dict(
        **series(np.arange(len(rows))),
        by_family=bins(rows['line']),
        by_phase=bins((np.count_nonzero(rows['board'], 1) - 1) * 8 // 92),
        by_score=bins(np.digitize(teacher, [-2000, -500, -200, 200, 500, 2000])),
        range=[float(pred.min()), float(pred.max())],
        endpoint_share=float(((pred == pred.min()) | (pred == pred.max())).mean()),
    )


@torch.no_grad()
def measure(model, rows):
    values = []
    for start in range(0, len(rows), 512):
        indices, buckets = chu.inputs(rows[start : start + 512], chu.PIECE_SQUARE, model.output_buckets)
        values.extend(model(torch.from_numpy(indices), torch.from_numpy(buckets)).numpy())
    return metrics(np.asarray(values, dtype=float), rows)


def coverage(rows):
    counts = np.zeros((8, chu.INPUTS), dtype=np.int64)
    identities = np.zeros((8, 82), dtype=np.int64)
    for start in range(0, len(rows), 1024):
        part = rows[start : start + 1024]
        features, phase = chu.inputs(part, chu.PIECE_SQUARE, 8)
        for k in np.unique(phase):
            selected = features[phase == k].ravel()
            counts[k] += np.bincount(selected[selected < chu.INPUTS], minlength=chu.INPUTS)
            board = part['board'][phase == k]
            identities[k] += np.bincount(board[board != 0].astype(int) - 1, minlength=82)
    return dict(
        identity_by_phase=identities.tolist(),
        row_exposures_by_phase=counts.tolist(),
        count=int(len(rows)),
        families=int(len(np.unique(rows['line']))),
        active_per_board=np.quantile(np.count_nonzero(rows['board'], axis=1), [0, 0.1, 0.5, 0.9, 1]).tolist(),
    )


@torch.no_grad()
def components(model, rows):
    groups = {}
    floor = ceil = n = 0
    samples = rows[np.linspace(0, len(rows) - 1, min(2048, len(rows)), dtype=int)]
    for i in range(0, len(samples), 128):
        part = samples[i : i + 128]
        features, buckets = chu.inputs(part, chu.PIECE_SQUARE, model.output_buckets)
        bags = torch.from_numpy(features.reshape(-1, features.shape[-1]))
        pre = (model.rows(bags) + model.bias).reshape(len(part), -1)
        floor += int((pre <= 0).sum())
        ceil += int((pre >= 1).sum())
        n += pre.numel()
        lanes = pre.clamp(0, 1)
        if model.activation == 'screlu':
            lanes = lanes.square()
        out = (lanes * model.head[buckets]).sum(1) + model.head_bias[buckets]
        total = model(torch.from_numpy(features), torch.from_numpy(buckets))
        for k in np.unique(buckets):
            mask = buckets == k
            g = groups.setdefault(
                str(k),
                dict(n=0, absolute_bypass=0.0, absolute_nonlinear=0.0, mean_prediction=0.0, mean_teacher=0.0),
            )
            g['n'] += int(mask.sum())
            g['absolute_bypass'] += float((total - out)[mask].abs().sum())
            g['absolute_nonlinear'] += float(out[mask].abs().sum())
            g['mean_prediction'] += float(total[mask].sum())
            g['mean_teacher'] += float(part['score'][mask].sum())
    for g in groups.values():
        for key in g.keys() - {'n'}:
            g[key] /= g['n']
    weights = model.head.detach().numpy()
    return dict(
        lower=floor / n,
        upper=ceil / n,
        buckets=groups,
        nonlinear_head_bounds=np.column_stack(
            (
                (weights.clip(max=0)).sum(1) + model.head_bias.detach().numpy(),
                (weights.clip(min=0)).sum(1) + model.head_bias.detach().numpy(),
            )
        ).tolist(),
    )


def load_original(width, source, store, out):
    if width == 64:
        ref = objects.get(source, 'checkpoints/full/update-000015625.json')['latest.pt']
        return torch.load(io.BytesIO(checked(source, ref)), weights_only=True, map_location='cpu')
    key = f'fits/width-{width}-s1352/update-000015625.json'
    restore(store, dict(key=key, sha256=digest(store.get(key))), out)
    return torch.load(out / 'latest.pt', weights_only=True, map_location='cpu')


def fetch_checkpoint(store, ref, out):
    restore(store, ref, out)
    return torch.load(out / 'latest.pt', weights_only=True, map_location='cpu')


def fit_arm(store, data, spec, work):
    name = arm_id(spec)
    base = 'controls/fits/' + name
    result_key = base + '/curve.json'
    if store.exists(result_key):
        return objects.get(store, result_key)
    out = work / name
    out.mkdir(exist_ok=True)
    torch.manual_seed(spec['seed'])
    change = spec['change']
    model = chu.make(
        spec['width'],
        activation='screlu' if change == 'squared' else 'crelu',
        bypass=change in ('bypass', 'linear'),
        output_buckets=8 if change == 'phase' else 1,
    )
    if change == 'linear':
        # Independently learned linear piece-square control with an intercept.
        for p in (model.rows.weight, model.bias, model.head):
            p.requires_grad_(False)
        model.head.zero_()
    model.constrain()
    if change == 'head-rate':
        optimizer = torch.optim.Adam(
            [dict(params=[model.rows.weight, model.bias]), dict(params=[model.head, model.head_bias])],
            lr=0.001,
        )
    else:
        optimizer = torch.optim.Adam([p for p in model.parameters() if p.requires_grad], lr=0.001)
    config = fit.configuration(
        dict(
            data.full_fit['requested_config'],
            shards=['input'],
            width=model.width,
            output_buckets=model.output_buckets,
            seed=spec['seed'],
            outcome_weight=0 if change == 'score-only' else 0.25,
        )
    )
    rows = data.training(spec['source'])
    batches = Batches(rows, spec)
    manifests = [
        dict(key=k, sha256=digest(store.get(k))) for k in store.list(base + '/step-') if k.endswith('.json')
    ]
    start = 0
    history = []
    if manifests:
        saved = objects.fetch(store, manifests[-1])
        if saved['spec'] != spec:
            raise ValueError('resume configuration differs')
        state = fetch_checkpoint(store, saved['checkpoint'], out)
        start = saved['updates']
        history = [objects.fetch(store, r) for r in manifests]
    elif spec['source'] == 'original':
        state = load_original(model.width, data.pilot, store, out)
        start = BLOCK
    else:
        state = None
    recovered = None
    prefix = base + '/checkpoints/update-'
    checkpoints = store.list(prefix)
    if checkpoints:
        last = checkpoints[-1]
        update = int(last[len(prefix) :].split('.')[0])
        if not manifests or update > start:
            recovered = dict(key=last, sha256=digest(store.get(last)))
            state = fetch_checkpoint(store, recovered, out)
            if state['spec'] != spec or state['updates'] != update:
                raise ValueError('incomplete step belongs to another study arm')
            start = update
    if state is not None:
        model.load_state_dict(state['model'])
        optimizer.load_state_dict(state['optimizer'])
    coverage_key = 'controls/coverage/' + spec['source'] + '.json.gz'
    if not store.exists(coverage_key):
        objects.save(store, coverage_key, coverage(rows))
    training_panel = cap_per_family(rows, 8)
    held = data.pilot_panel if spec['source'] == 'original' else data.internal_panel

    def publish(updates, seconds, last_loss, ref=None):
        raw = template.export(model)
        ident = digest(raw)
        filename = ident + '.nnue'
        (out / filename).write_bytes(raw)
        if ref is None:
            torch.save(
                dict(
                    model=model.state_dict(),
                    optimizer=optimizer.state_dict(),
                    spec=spec,
                    updates=updates,
                    seconds=seconds,
                    last_loss=last_loss,
                ),
                out / 'latest.pt',
            )
            ref = checkpoint(store, base + '/checkpoints', out, dict(model=filename, updates=updates))
        model_key = 'models/' + filename
        assets.put(store, model_key, raw)
        entry = dict(
            spec=spec,
            updates=updates,
            model=dict(key=model_key, sha256=ident),
            checkpoint=ref,
            examples=1024 * updates,
            seconds=seconds,
            latest_loss=last_loss,
            held=measure(model, held),
            train=measure(model, training_panel),
            pilot=measure(model, data.pilot_panel),
            components=components(model, held),
            native_parity=stack.native_parity(raw, work / 'models', stack.ENGINES / 'mshogi'),
        )
        objects.save(store, f'{base}/step-{updates:07}.json', entry)
        history.append(entry)

    if recovered:
        publish(start, state['seconds'], state['last_loss'], recovered)
    elif start == BLOCK and not history:
        publish(BLOCK, 0, None)
    # Equal-work comparisons at 1x, 2x and 4x. Compare an LR restart separately.
    for stop in (BLOCK, 2 * BLOCK, 4 * BLOCK):
        if stop <= start:
            continue
        timer = time.monotonic()
        model.train()
        for step in range(start, stop):
            lr = fit.learning_rate(config, step, BLOCK)
            if spec['schedule'] == 'restart' and step >= BLOCK:
                lr = fit.learning_rate(config, step - BLOCK, 3 * BLOCK)
            optimizer.param_groups[0]['lr'] = lr * (100 if change == 'linear' else 1)
            if change == 'head-rate':
                optimizer.param_groups[1]['lr'] = 8 * lr
            batch = fit.tensors(batches.batch(step), config)
            optimizer.zero_grad(set_to_none=True)
            loss = fit.loss(model, batch, config, torch.device('cpu')).mean()
            loss.backward()
            optimizer.step()
            model.constrain()
        publish(stop, time.monotonic() - timer, float(loss.detach()))
        start = stop
    target = (0.75 / (1 + np.exp(-SLOPE * rows['score'].astype(float))) + 0.25 * rows['result'] / 2).mean()
    intercept = float(np.log(target / (1 - target)) / SLOPE)
    result = dict(
        spec=spec,
        coverage=coverage_key,
        intercept=metrics(np.full(len(held), intercept), held),
        source=(
            objects.get(data.pilot, 'fits/deep/fit.json')['shards']
            if spec['source'] == 'matched-deep'
            else data.full_fit['shards']
        ),
        row_digest=digest(rows.tobytes()),
        rows=len(rows),
        unique=len(np.unique(shards.keys(rows))),
        families=len(np.unique(rows['line'])),
        curve=[
            dict(
                updates=e['updates'],
                model=e['model'],
                held_mse=e['held']['target_mse'],
                held_mae=e['held']['mae'],
                train_mse=e['train']['target_mse'],
                seconds=e['seconds'],
            )
            for e in history
        ],
    )
    objects.save(store, result_key, result)
    return result


def train(store, cfg, work, index, specs=None):
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    data = Data(gcp.GCSStore(study.PILOT), work)
    return [fit_arm(store, data, spec, work) for spec in (groups()[index] if specs is None else specs)]
