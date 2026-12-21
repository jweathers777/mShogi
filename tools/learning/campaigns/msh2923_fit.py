"""Paired Chu initialization, archived target fold and fixed family schedule."""

import time

import numpy as np
import torch

from tools.experiments import gcp
from tools.experiments.core import digest
from tools.learning import chu_template as chu, fit, shards, template
from tools.learning.campaign import objects
from . import msh1355 as prior, msh1355_training as training, msh1355_width as width
from . import msh2922 as probe, msh2922_mapping as mapping
from .msh1355_audit import local_shards, checked

from .msh2923 import ARMS, SEEDS, STEPS

BUCKET = 'gs://mshogi-experiments-216675633801/'
FOLD = '22e86f326191ecfd73d9d578a851c556392e3717e5b687c358f2ff4f41efdc44'
VALIDATION = '6aa938dcc9247890d1e6285eca190de129e3af248bc9721ee7684d5acc314524'


def blocks(raw, seed):
    if digest(raw) != probe.SHOGI_ID:
        raise ValueError('incorrect Shogi checkpoint')
    result = {}
    for control in ('mapped', 'piece', 'spatial'):
        _, p, _, mapped = mapping.project(raw, 'shogi', control)
        result[control] = p['rows']
    original = result['mapped']
    mask = np.isin(np.arange(chu.INPUTS) // 144 % 41, list(mapped))
    # Independently randomize coefficients within each owner and lane. Keep
    # every zero, nonzero, marginal and bias. Break row-vector coherence.
    rng = np.random.default_rng([seed, 64])
    random = original.copy()
    for owner in np.split(random, 2):
        for lane in owner.T:
            active = lane != 0
            lane[active] = rng.permutation(lane[active])
    result['mask'] = random
    if not np.array_equal(random == 0, original == 0):
        raise ValueError('random control lost coefficient support')
    audit = {}
    for name, table in result.items():
        changes = int(np.any(table != original, axis=1).sum())
        if not np.array_equal(np.any(table != 0, axis=1), mask):
            raise ValueError('control changed mapped row coverage')
        for a, b in zip(np.split(table, 2), np.split(original, 2), strict=True):
            np.testing.assert_array_equal(np.sort(a, axis=0), np.sort(b, axis=0))
        if (changes == 0) != (name == 'mapped'):
            raise ValueError('correspondence control failed')
        audit[name] = dict(changed_rows=changes, mask_rows=int(mask.sum()), sha256=digest(table.tobytes()))
    return result, p['bias'], mask, audit


def initial(seed, arm, donor, bias, state=None):
    torch.manual_seed(seed)
    model = chu.make(1024)
    if arm == 'continued':
        model.load_state_dict(state['model'])
    elif arm != 'scratch':
        with torch.no_grad():
            model.rows.weight[:-1, :64].copy_(torch.from_numpy(donor[arm] / 127))
            model.bias[:64].copy_(torch.from_numpy(bias / 127))
    return model


def fold(work):
    pilot = gcp.GCSStore(prior.PILOT)
    info = objects.get(pilot, 'fits/full/fit.json')
    arrays = []
    for key, ident in [('shards', FOLD), ('validation_shards', VALIDATION)]:
        if info[key]['sha256'] != ident:
            raise ValueError('changed source shard manifest')
        arrays.append(shards.dataset(local_shards(pilot, info[key], work, key))[1])
    full, valid = arrays
    held = fit.held_out(full['line'], 16)
    dev = full[held]
    protected = np.unique(chu.keys(np.concatenate((dev, valid))))
    pool = full[~held]
    pool = pool[~np.isin(chu.keys(pool), protected)]
    if (len(pool), len(np.unique(pool['line'])), len(valid), len(np.unique(valid['line']))) != (
        678474,
        2711,
        7809,
        32,
    ):
        raise ValueError('historical split changed')
    return pool, training.cap_per_family(dev, 128), valid, info


class Schedule:
    """Each step is addressable, so interrupted fits resume at the same batch."""

    def __init__(self, rows, seed):
        self.seed = seed
        self.order = np.argsort(rows['line'], kind='stable')
        f, offset, self.count = np.unique(rows['line'][self.order], return_index=True, return_counts=True)
        self.offset = offset
        self.families = np.random.default_rng([seed, 1]).permutation(len(f))

    def indices(self, step):
        n = 64 if step < 128 else 256 if step < 512 else 1024
        rng = np.random.default_rng([self.seed, 2, step])
        families = self.families[rng.integers(n, size=1024)]
        return np.sort(self.order[self.offset[families] + rng.integers(self.count[families])])


def worker(store, cfg, work, index):
    from . import msh2923_eval as evaluation

    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    seed = SEEDS[index // 2]
    arms = ARMS[:3] if index % 2 == 0 else ARMS[3:]
    rows, dev, valid, info = fold(work)
    config = fit.configuration(
        dict(info['requested_config'], shards=['input'], width=1024, output_buckets=1, seed=seed)
    )
    if (
        config['feature_map'],
        config['outcome_weight'],
        config['score_scale'],
        config['score_log_odds_per_cp'],
        config['learning_rate'],
        config['final_learning_rate'],
    ) != (chu.PIECE_SQUARE, 0.25, 1.0, training.SLOPE, 0.001, 0.0001):
        raise ValueError('historical objective or schedule differs')
    shogi = gcp.GCSStore(BUCKET + probe.SHOGI)
    donor_raw = checked(shogi, dict(key='epoch-032-' + probe.SHOGI_ID + '.nnue', sha256=probe.SHOGI_ID))
    donor, bias, mask, audit = blocks(donor_raw, seed)
    source = gcp.GCSStore(prior.STORE)
    selected = objects.get(source, 'controls/closeout.json')['selected']
    if (selected['model']['sha256'], selected['updates'], selected['checkpoint']['sha256']) != (
        probe.CHU_ID,
        15625,
        '4f614c84a0992e46366c8ae0a40060eb5efb8934356cef84fb5f134506898d01',
    ):
        raise ValueError('incorrect frozen Chu parent')
    width.restore(source, selected['checkpoint'], work)
    state = torch.load(work / 'latest.pt', weights_only=True, map_location='cpu')
    frozen = initial(seed, 'continued', donor, bias, state)
    if digest(template.export(frozen)) != probe.CHU_ID:
        raise ValueError('float checkpoint failed native re-export')
    bank = evaluation.load_bank(work, rows)
    # Frozen scores are invariant over both seeds and all four checkpoints.
    if index == 0 and not store.exists('diagnostics/frozen.json.gz'):
        ref = evaluation.measure(
            frozen, frozen.rows.weight.detach(), mask, dev, valid, bank, work, 'frozen', True
        )
        target = 0.75 / (1 + np.exp(-training.SLOPE * rows['score'])) + 0.25 * rows['result'] / 2
        constant = float(target.mean())
        logit = np.log(constant / (1 - constant)) / training.SLOPE
        ref['training_constant'] = evaluation.statistics(np.full(len(valid), logit), valid)
        objects.save(store, 'diagnostics/frozen.json.gz', ref)
    order = Schedule(rows, seed)
    output = dict(seed=seed, audit=audit, arms={})
    keys = chu.keys(rows)
    for arm in arms:
        prefix = f'fits/{seed}/{arm}'
        model = initial(seed, arm, donor, bias, state)
        start_rows = model.rows.weight.detach().clone()
        start_bias = model.bias.detach().clone()
        optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
        out = work / arm
        out.mkdir()
        seen = np.zeros(len(rows), bool)
        start = time.monotonic()
        result = []
        for i, step in enumerate(STEPS):
            refkey = f'{prefix}/update-{step:09d}.json'
            if store.exists(refkey):
                # Restore a valid existing fit even after diagnostics fail.
                ref = dict(key=refkey, sha256=digest(store.get(refkey)))
                width.restore(store, ref, out)
                checkpoint = torch.load(out / 'latest.pt', weights_only=True, map_location='cpu')
                if (checkpoint['step'], checkpoint['seed'], checkpoint['arm']) != (step, seed, arm):
                    raise ValueError('checkpoint identity changed')
                model.load_state_dict(checkpoint['model'])
                optimizer.load_state_dict(checkpoint['optimizer'])
                seen[checkpoint['seen'].numpy()] = True
            else:
                for t in range(STEPS[i - 1] if i else 0, step):
                    indices = order.indices(t)
                    seen[indices] = True
                    optimizer.param_groups[0]['lr'] = fit.learning_rate(config, t, 15625)
                    optimizer.zero_grad(set_to_none=True)
                    loss = fit.loss(
                        model, fit.tensors(rows[indices], config), config, torch.device('cpu')
                    ).mean()
                    loss.backward()
                    optimizer.step()
                    model.constrain()
                binary = template.export(model)
                name = digest(binary) + '.nnue'
                (out / name).write_bytes(binary)
                torch.save(
                    dict(
                        model=model.state_dict(),
                        optimizer=optimizer.state_dict(),
                        seed=seed,
                        arm=arm,
                        step=step,
                        config=config,
                        seen=torch.from_numpy(np.flatnonzero(seen)),
                        source=info['shards'],
                        validation=info['validation_shards'],
                        parent=selected,
                        donor=probe.SHOGI_ID,
                        worker=cfg['image'],
                    ),
                    out / 'latest.pt',
                )
                ref = width.checkpoint(store, prefix, out, dict(model=name, updates=step))
            key = f'diagnostics/{seed}/{arm}/{step}.json.gz'
            if not store.exists(key):
                metrics = evaluation.measure(
                    model, start_rows, mask, dev, valid, bank, work, arm, step == 2048, start_bias
                )
                metrics.update(
                    step=step,
                    seed=seed,
                    arm=arm,
                    exposures=1024 * step,
                    rows=int(seen.sum()),
                    distinct=int(len(np.unique(keys[seen]))),
                    families=int(len(np.unique(rows['line'][seen]))),
                    seconds=time.monotonic() - start,
                    checkpoint=ref,
                )
                objects.save(store, key, metrics)
            result.append(dict(key=key, sha256=digest(store.get(key))))
        output['arms'][arm] = result
    return output
