"""Chu refit experiment on the protected pilot fold, or a small local producer shard.

Run with --help. An archive fit reads the pinned manifests from MSH-292.3.
All outputs are local. Decisions and campaign limits are in MSH-135.12.
"""

import argparse
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import subprocess
import time

import numpy as np
import torch
from torch import nn

from tools.experiments.core import digest
from tools.learning import chu_template as chu, fit, shards, stack, template
from . import msh1355_training as historical, msh2923_fit

SLOPE = historical.SLOPE
SEEDS = (135201, 135202)
ARMS = {
    f'{rate}-{sharing}-{target}': (rate, sharing, target)
    for rate, sharing, target in product(('cp', 'logit'), ('local', 'shared'), ('blend', 'score'))
}
ARMS['logit-shared-huber'] = ('logit', 'shared', 'huber')


class Refit(nn.Module):
    """Piece identities can learn an additive embedding shared across their 144 squares."""

    def __init__(self, width, sharing):
        super().__init__()
        self.net = chu.make(width)
        self.shared = None
        if sharing:
            self.shared = nn.EmbeddingBag(83, width, mode='sum', padding_idx=82)
            nn.init.zeros_(self.shared.weight)

    def forward(self, inputs, buckets):
        if self.shared is None:
            return self.net(inputs, buckets)
        x = inputs.reshape(-1, inputs.shape[-1])
        lanes = self.net.rows(x) + self.shared(x // 144) + self.net.bias
        return lanes.clamp(0, 1).reshape(len(inputs), -1) @ self.net.head[0] + self.net.head_bias[0]

    @torch.no_grad()
    def constrain(self):
        self.net.constrain()
        if self.shared is not None:
            limit = self.net.limits()[0]
            shared = self.shared.weight[:-1, None, :].clamp_(-limit, limit)
            local = self.net.rows.weight[:-1].reshape(82, 144, self.net.width)
            local.clamp_(min=-limit - shared, max=limit - shared)

    @torch.no_grad()
    def folded(self):
        net = deepcopy(self.net)
        if self.shared is not None:
            net.rows.weight[:-1].reshape(82, 144, net.width).add_(self.shared.weight[:-1, None, :])
        return net


def inputs(rows):
    x, b = chu.inputs(rows, chu.PIECE_SQUARE, 1)
    return torch.from_numpy(x), torch.from_numpy(b)


def local_fold(path):
    header, rows = shards.read(path)
    if rows.dtype != chu.DTYPE or header['nodes'] != 2000:
        raise ValueError('local probe expects 2,000-node Chu quiet-position data')
    families = np.random.default_rng(135212).permutation(np.unique(rows['line']))
    n = len(families) // 4
    if n < 1:
        raise ValueError('need at least four complete families')
    dev = rows[np.isin(rows['line'], families[:n])]
    valid = rows[np.isin(rows['line'], families[n : 2 * n])]
    train = rows[np.isin(rows['line'], families[2 * n :])]
    valid_keys = chu.keys(valid)
    train = train[~np.isin(chu.keys(train), np.concatenate((chu.keys(dev), valid_keys)))]
    dev = dev[~np.isin(chu.keys(dev), valid_keys)]
    if not all(map(len, (train, dev, valid))):
        raise ValueError('empty family fold')
    return train, dev, valid


def train_arm(rows, arm, seed, steps, batch_size, width):
    rate, sharing, target = ARMS[arm]
    torch.manual_seed(seed)
    model = Refit(width, sharing == 'shared')
    net = model.net
    parameters = [net.bias, net.rows.weight]
    if model.shared is not None:
        parameters.append(model.shared.weight)
    # This is Adam in cp coordinates. Dividing by the calibration slope gives
    # a nominal rate of one logit unit, preserving initial predictions and hidden gradients.
    gain = 1 / SLOPE if rate == 'logit' else 1
    optimizer = torch.optim.Adam([dict(params=parameters), dict(params=[net.head, net.head_bias])])
    start_head = net.head.detach().clone()
    order = historical.Batches(rows, {'source': 'fold', 'seed': seed})
    for step in range(steps):
        if batch_size == 1024:
            batch = order.batch(step)
        else:
            rng = np.random.default_rng([seed, step])
            batch = rows[rng.integers(len(rows), size=batch_size)]
        lr = fit.learning_rate(fit.DEFAULTS, step, steps)
        optimizer.param_groups[0]['lr'] = lr
        optimizer.param_groups[1]['lr'] = lr * gain
        x, b = inputs(batch)
        cp = torch.from_numpy(batch['score'].astype(np.float32))
        predicted = model(x, b)
        if target == 'huber':
            loss = nn.functional.huber_loss(predicted * SLOPE, cp * SLOPE, delta=200 * SLOPE)
        else:
            probability = (cp * SLOPE).sigmoid()
            if target == 'blend':
                outcome = torch.from_numpy(batch['result'].astype(np.float32) / 2)
                probability = 0.75 * probability + 0.25 * outcome
            loss = ((predicted * SLOPE).sigmoid() - probability).square().mean()
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        model.constrain()
    return (
        model,
        optimizer,
        dict(
            head_max_delta=float((net.head.detach() - start_head).abs().max()),
            head_mean_abs=float(net.head.detach().abs().mean()),
        ),
    )


def classical_table(binary):
    value = json.loads(subprocess.check_output([binary, '--classical-table']))
    return np.array(value['placement']), value['tempo']


def classical_scores(rows, table, tempo):
    values = np.zeros(len(rows), dtype=table.dtype)
    r, sq = np.nonzero(rows['board'])
    code = rows['board'][r, sq].astype(int) - 1
    gote = code // 41
    sign = np.where(rows['side'][r] == gote, 1, -1)
    np.add.at(values, r, sign * table[code % 41, np.where(gote, 143 - sq, sq)])
    return values + tempo


def geometry():
    """Common smooth placement basis. No piece values or classical coefficients enter a fit."""
    sq = np.arange(144)
    advance = np.broadcast_to(11 - sq // 12, (41, 144)).copy()
    center = np.broadcast_to(np.minimum(sq % 12, 11 - sq % 12), (41, 144))
    # The classical placement basis caps Lion advancement. This oracle-like
    # positive control deliberately supplies that prior, including promoted Kirin.
    for piece in (19, 31, 39, 40):
        advance[piece] = np.minimum(advance[piece], 7)
    return np.stack((np.ones_like(advance), advance, center), axis=-1)


def linear_fit(rows, basis, known=None):
    """Learn a control by ridge regression, using one intercept and shared piece coefficients."""
    width = basis.shape[-1]
    n = 41 * width + 1
    gram, rhs = np.eye(n), np.zeros(n)
    for i in range(0, len(rows), 2048):
        batch = rows[i : i + 2048]
        design = np.zeros((len(batch), n))
        r, sq = np.nonzero(batch['board'])
        code = batch['board'][r, sq].astype(int) - 1
        gote, piece = np.divmod(code, 41)
        sign = np.where(batch['side'][r] == gote, 1, -1)
        features = basis[piece, np.where(gote, 143 - sq, sq)] * sign[:, None]
        for j in range(width):
            np.add.at(design, (r, piece * width + j), features[:, j])
        design[:, -1] = 1
        target = batch['score'] if known is None else classical_scores(batch, *known)
        gram += design.T @ design
        rhs += design.T @ target
    coef = np.linalg.solve(gram, rhs)
    return np.einsum('psk,pk->ps', basis, coef[:-1].reshape(41, width)), coef[-1]


def stats(pred, rows):
    teacher = rows['score'].astype(float)
    if not len(rows):
        return None
    r = np.corrcoef(teacher, pred)[0, 1] if np.ptp(pred) and np.ptp(teacher) else None
    outcome = rows['result'].astype(float) / 2
    p = 1 / (1 + np.exp(-SLOPE * np.clip(pred, -50000, 50000)))
    return dict(
        n=len(rows),
        mae=float(np.abs(pred - teacher).mean()),
        correlation=r,
        outcome_brier=float(((p - outcome) ** 2).mean()),
    )


def metrics(pred, rows):
    balanced = np.abs(rows['score']) <= 200
    families = {}
    for family in np.unique(rows['line']):
        here = rows['line'] == family
        families[str(family)] = dict(
            all=stats(pred[here], rows[here]), balanced=stats(pred[here & balanced], rows[here & balanced])
        )
    phases = (np.count_nonzero(rows['board'], axis=1) - 1) * 8 // chu.MAX_PIECES
    return dict(
        all=stats(pred, rows),
        balanced=stats(pred[balanced], rows[balanced]),
        families=families,
        occupancy_octiles={str(k): stats(pred[phases == k], rows[phases == k]) for k in np.unique(phases)},
    )


def linear_export(placement, tempo):
    """Use the existing mover-minus-opponent bypass. Only own-piece rows are nonzero."""
    model = chu.make(1, bypass=True)
    with torch.no_grad():
        model.rows.weight.zero_()
        model.head.zero_()
        model.head_bias.fill_(float(tempo))
        model.bypass.weight.zero_()
        model.bypass.weight[: 41 * 144, 0].copy_(torch.as_tensor(placement).reshape(-1))
    return template.export(model)


@torch.no_grad()
def exported_scores(raw, net, rows):
    # Evaluate exported integer parameters in float64. Their proven accumulator
    # and head bounds fit exactly. Round and clip with the native conventions.
    shape, _, _, p = template.decode(raw)
    width = shape['width']
    table = torch.from_numpy(np.vstack((p['rows'].reshape(-1, width), np.zeros((1, width)))).copy())
    bias, head = (torch.from_numpy(p[k].copy()) for k in ('bias', 'head'))
    pred, errors = [], []
    for i in range(0, len(rows), 256):
        x, b = inputs(rows[i : i + 256])
        lanes = nn.functional.embedding_bag(x.flatten(0, 1), table, mode='sum') + bias
        scaled = (lanes.clamp(0, 127).reshape(len(x), -1) @ head.double() + p['head_bias'][0]) / (127 * 64)
        scores = (scaled.sign() * (scaled.abs() + 0.5).floor()).clamp(-20000, 20000)
        pred.extend(scores.tolist())
        errors.extend((scores - net(x, b)).abs().tolist())
    return np.array(pred), dict(mean=float(np.mean(errors)), max=float(np.max(errors)))


def execute(args, fold=None):
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(args.threads)
    torch.use_deterministic_algorithms(True)
    if fold is not None:
        train, dev, valid = fold
    elif args.shard:
        train, dev, valid = local_fold(args.shard)
    else:
        train, dev, valid, _ = msh2923_fit.fold(out)
    split = dict(development=dev, validation=valid)
    table, tempo = classical_table(args.bin_dir / 'chu_study')
    if args.arm == 'controls':
        basis = geometry()
        controls = dict(
            classical=(table, tempo),
            piece=linear_fit(train, basis[:, :, :1]),
            placement=linear_fit(train, basis),
            known=linear_fit(train, basis, (table, tempo)),
        )
        data = {}
        for role, held in split.items():
            data[role] = dict(zero=metrics(np.zeros(len(held)), held))
            for label, (places, offset) in controls.items():
                pred = classical_scores(held, places, offset)
                data[role][label] = metrics(pred, held)
                if label == 'known':
                    error = np.abs(pred - classical_scores(held, table, tempo))
                    data[role][label]['recovery_mae_cp'] = float(error.mean())
        np.save(out / 'training-keys.npy', np.unique(chu.keys(train)), allow_pickle=False)
        data['controls'] = {}
        for label, (places, offset) in controls.items():
            raw = linear_export(places, offset)
            n = stack.native_parity(raw, out / 'models', args.bin_dir / 'mshogi')
            data['controls'][label] = dict(model=digest(raw), native_parity=n)
    else:
        started = time.monotonic()
        model, optimizer, data = train_arm(train, args.arm, args.seed, args.steps, args.batch, args.width)
        data['fit_seconds'] = time.monotonic() - started
        net = model.folded()
        x, b = inputs(dev[:128])
        torch.testing.assert_close(net(x, b), model(x, b), rtol=2e-5, atol=0.1)
        raw = template.export(net)
        model_dir = out / 'models'
        data['native_parity'] = stack.native_parity(raw, model_dir, args.bin_dir / 'mshogi')
        data['model'] = digest(raw)
        data['seed'] = args.seed
        data['width'] = args.width
        data['steps'] = args.steps
        data['batch'] = args.batch
        data['arm'] = args.arm
        torch.save(
            dict(
                model=model.state_dict(),
                optimizer=optimizer.state_dict(),
                steps=args.steps,
                batch=args.batch,
                seed=args.seed,
                arm=args.arm,
                width=args.width,
            ),
            out / 'checkpoint.pt',
        )
        for role, held in split.items():
            pred, error = exported_scores(raw, net, held)
            data[role] = dict(metrics(pred, held), quantization_cp=error)
    data['input'] = {
        name: dict(rows=len(v), families=len(np.unique(v['line'])), digest=digest(v.tobytes()))
        for name, v in dict(training=train, **split).items()
    }
    (out / 'result.json').write_text(json.dumps(data, allow_nan=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        '--archive', action='store_true', help='retrieve verified historical data on the paid worker'
    )
    source.add_argument('--shard', type=Path, help='local smoke shard, independent family split')
    parser.add_argument('--bin-dir', required=True, type=Path)
    parser.add_argument('--output', type=Path, required=True, help='one directory per arm and seed')
    parser.add_argument('--arm', choices=['controls', *ARMS], required=True)
    parser.add_argument('--seed', type=int, choices=SEEDS, default=SEEDS[0])
    parser.add_argument('--steps', type=int, default=historical.BLOCK)
    parser.add_argument('--batch', type=int, default=1024)
    parser.add_argument('--width', type=int, default=64)
    parser.add_argument('--threads', type=int, default=4)
    opts = parser.parse_args()
    if min(opts.steps, opts.batch, opts.width, opts.threads) < 1:
        parser.error('steps, batch, width and threads must be positive')
    execute(opts)
