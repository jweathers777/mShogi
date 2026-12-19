"""Fixed-work control and ranking continuations, with identical data and optimizer state."""

import time

import numpy as np
import torch
from torch.nn import functional as F
from tools.experiments import gcp
from tools.experiments.core import digest
from tools.learning import assets, chu_template as chu, fit, stack, template
from tools.learning.campaign import objects
from . import msh1355 as prior, msh1355_training as training, msh1355_width as width
from . import msh1357 as campaign, msh1357_pairs as pairs, msh1357_eval as evaluation


def packed(examples):
    out = np.zeros(2 * len(examples), chu.DTYPE)
    for i, example in enumerate(examples):
        for j, r in enumerate(example['rows']):
            row = out[2 * i + j]
            row['board'], row['side'], row['result'] = r['board'], r['side'], r['result']
            row['line'] = row['game'] = example['family']
            row['score'] = example['labels'][1]['child_cp'][j]
    return out


def objective(pred, absolute_target, pair_scores, weight):
    absolute = ((pred * training.SLOPE).sigmoid() - absolute_target).square().mean()
    # Both vectors are from the next side to move; reversing both signs preserves ordering.
    actual = pred[-64:].reshape(-1, 2)
    delta = (actual[:, 0] - actual[:, 1]) / 200
    target = ((pair_scores[:, 0] - pair_scores[:, 1]) / 200).sigmoid()
    rank = F.binary_cross_entropy_with_logits(delta, target)
    return absolute + weight * rank


def train_arm(store, work, state_path, raw, original, seed, weight, rows, pair_rows, config):
    mode = 'ranking' if weight else 'control'
    name = f'{seed}/{mode}'
    out = work / str(seed) / mode
    out.mkdir(parents=True)
    state = torch.load(state_path, weights_only=True, map_location='cpu')
    model = chu.make(1024)
    model.load_state_dict(state['model'])
    if digest(template.export(model)) != digest(raw):
        raise ValueError('frozen optimizer checkpoint does not reproduce the screened model')
    optimizer = torch.optim.Adam(model.parameters(), lr=0.0001)
    optimizer.load_state_dict(state['optimizer'])
    for group in optimizer.param_groups:
        group['lr'] = 0.0001
    rng = np.random.default_rng(seed)
    t = time.monotonic()
    for _ in range(campaign.STEPS):
        old = rows[np.sort(rng.integers(len(rows), size=960))]
        indices = 2 * rng.integers(len(pair_rows) // 2, size=32)
        selected = pair_rows[np.stack((indices, indices + 1), axis=1).ravel()]
        batch = np.concatenate((old, selected))
        x, b, target = fit.tensors(batch, config)
        pred = model(x, b)
        loss = objective(
            pred, target, torch.from_numpy(selected['score'].astype('float32').reshape(-1, 2)), weight
        )
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        model.constrain()
    seconds = time.monotonic() - t
    binary = template.export(model)
    ident = digest(binary)
    filename = ident + '.nnue'
    path = out / filename
    path.write_bytes(binary)
    torch.save(
        dict(
            model=model.state_dict(),
            optimizer=optimizer.state_dict(),
            parent=original,
            seed=seed,
            additional_steps=campaign.STEPS,
            ranking_weight=weight,
        ),
        out / 'latest.pt',
    )
    ref = width.checkpoint(store, 'fits/' + name, out, dict(model=filename, updates=15625 + campaign.STEPS))
    key = 'models/' + filename
    assets.put(store, key, binary)
    parity = stack.native_parity(binary, work / 'parity', stack.ENGINES / 'mshogi')
    return (
        dict(
            model=dict(key=key, sha256=ident),
            checkpoint=ref,
            seconds=seconds,
            parity=parity,
            weight=weight,
            seed=seed,
            steps=campaign.STEPS,
        ),
        path,
    )


def compare(store, cfg, work, index):
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    source = gcp.GCSStore(prior.STORE)
    pilot = gcp.GCSStore(prior.PILOT)
    data = training.Data(pilot, work)
    matched = objects.get(store, pairs.PAIRS)
    train_pairs = [p for p in matched['pairs'] if p['role'] == 'train' and p['labels'][1] is not None]
    archived = objects.get(source, 'controls/closeout.json')['selected']
    if (
        archived['model']['sha256'] != '0f1000646d0f68b97b644c5c6f9a8aa52441f222b2e0f00548e981cc1c4291e8'
        or archived['updates'] != 15625
    ):
        raise ValueError('unexpected Chu finalist')
    frozen = work / 'frozen'
    frozen.mkdir()
    width.restore(source, archived['checkpoint'], frozen)
    original_path = frozen / (archived['model']['sha256'] + '.nnue')
    raw = original_path.read_bytes()
    if digest(raw) != archived['model']['sha256']:
        raise ValueError('incorrect frozen export')
    keys = pairs.inputs(data.pool['full'])
    lock = set(matched['locked'])
    rows = data.pool['full'][np.array([k not in lock for k in keys])]
    pair_rows = packed(train_pairs)
    config = fit.configuration(
        dict(data.full_fit['requested_config'], shards=['input'], width=1024, output_buckets=1)
    )
    if (config['outcome_weight'], config['score_scale'], config['score_log_odds_per_cp']) != (
        0.25,
        1.0,
        training.SLOPE,
    ):
        raise ValueError('absolute supervision changed')
    seed = campaign.SEEDS[index]
    models = {}
    paths = {}
    for mode, weight in [('control', 0.0), ('ranking', 0.02)]:
        models[mode], paths[mode] = train_arm(
            store, work, frozen / 'latest.pt', raw, archived, seed, weight, rows, pair_rows, config
        )
    if index == 0:
        paths['frozen'] = original_path
    # Diagnostics start only after both fixed exports have been published.
    evaluations = {}
    for mode, path in paths.items():
        report = evaluation.measure(path, source, data, matched, keys)
        evaluations[mode] = objects.save(store, f'evaluation/{seed}/{mode}.json.gz', report)
    return dict(
        seed=seed,
        frozen=archived,
        models=models,
        evaluations=evaluations,
        absolute_rows=len(rows),
        absolute_families=len(np.unique(rows['line'])),
        ranking_families=len(train_pairs),
    )
