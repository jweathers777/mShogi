"""Historical measurements on fixed boards, sibling judgments and native fixtures."""

import numpy as np
import torch

from tools.experiments import gcp
from tools.experiments.core import digest
from tools.learning import chu_template as chu, stack, template
from . import msh1355_panels as panels, msh1355_training as training
from . import msh2922 as probe, msh2922_mapping as mapping
from .msh2923_fit import BUCKET


def load_bank(work, pool):
    store = gcp.GCSStore(BUCKET.rstrip('/'))
    for key, ident in [
        (
            probe.STUDY + '/' + panels.CONFIRM_PANEL,
            '17ada9b23a45b1dcc0c8e32f41e914f2b630a961ba546d25c3d4393809d0b1dd',
        ),
        (
            probe.RANK + '/data/matched-pairs.json.gz',
            '139945cf6c445e08aa960bb82bf68c70dee206f942256a37c568caf0cac8ef25',
        ),
    ]:
        path = work / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(store.get(key))
        probe.checked(path, ident)
    roots = probe.read(work / probe.STUDY / panels.CONFIRM_PANEL)['roots']
    bank, played, _ = probe.banks(work, set(k.tobytes() for k in chu.keys(pool)))
    return roots, bank, played


def activations(model, initial, initial_bias, mask, rows):
    """Fixed held inputs. Split outgoing score into the two blocks; no extra fits."""
    x, b = chu.inputs(rows, chu.PIECE_SQUARE, 1)
    x = torch.from_numpy(x)
    w = model.rows.weight
    # Compute in batches to bound the board x slots x width expansion.
    now = torch.cat([model.rows(z.reshape(-1, z.shape[-1])) for z in x.split(16)]) + model.bias
    old = (
        torch.cat(
            [
                torch.nn.functional.embedding_bag(
                    z.reshape(-1, z.shape[-1]), initial, mode='sum', padding_idx=model.pad
                )
                for z in x.split(16)
            ]
        )
        + initial_bias
    )
    points = rows['result'] / 2
    head = model.head.reshape(1, 2, -1)
    out = {}
    pre = now.reshape(len(x), 2, -1)
    for name, sl in [('first64', slice(0, 64)), ('fresh960', slice(64, None)), ('all', slice(None))]:
        a = now[:, sl]
        v = a.clamp(0, 1)
        old_v = old[:, sl].clamp(0, 1)
        centered = v - v.mean(0)
        gram = centered @ centered.T
        variance = gram.diag().sum()
        scores = (pre[:, :, sl].clamp(0, 1) * head[:, :, sl]).sum((1, 2)).numpy()
        masks = {'mapped': torch.from_numpy(mask), 'unmapped': torch.from_numpy(~mask)}
        drift = {}
        for role, m in masks.items():
            current = w[:-1, sl][m]
            baseline = initial[:-1, sl][m]
            diff = current - baseline
            drift[role] = dict(
                rms=float(diff.square().mean().sqrt()),
                fraction_rows_changed=float((diff != 0).any(1).float().mean()),
                cosine=float(
                    torch.nn.functional.cosine_similarity(current.flatten(), baseline.flatten(), dim=0)
                ),
            )
        out[name] = dict(
            low=float((a <= 0).float().mean()),
            high=float((a >= 1).float().mean()),
            effective_rank=float(variance.square() / gram.square().sum()) if variance else 0,
            hidden_correlation=float(
                torch.nn.functional.cosine_similarity(
                    centered.flatten(), (old_v - old_v.mean(0)).flatten(), dim=0
                )
            ),
            hidden_rms_change=float((v - old_v).square().mean().sqrt()),
            drift=drift,
            score_sd=float(scores.std()),
            win_minus_loss=float(scores[points == 1].mean() - scores[points == 0].mean()),
            solo_brier=float(
                (
                    (1 / (1 + np.exp(-training.SLOPE * (scores + float(model.head_bias[0])))) - points) ** 2
                ).mean()
            ),
        )
    return out


def statistics(scores, rows):
    absolute = probe.absolute(scores, rows, training.SLOPE)
    p = 1 / (1 + np.exp(-training.SLOPE * scores))
    y = rows['result'] / 2
    target = 0.75 / (1 + np.exp(-training.SLOPE * rows['score'].astype(float))) + 0.25 * y
    per_family = {}
    for f in np.unique(rows['line']):
        sub = rows['line'] == f
        per_family[str(int(f))] = dict(
            n=int(sub.sum()),
            wins=int((sub & (y == 1)).sum()),
            losses=int((sub & (y == 0)).sum()),
            win_forecast_sum=float(p[sub & (y == 1)].sum()),
            loss_forecast_sum=float(p[sub & (y == 0)].sum()),
            brier=float(np.square(p[sub] - y[sub]).mean()),
            mae=float(np.abs(p[sub] - y[sub]).mean()),
            blended=float(((p[sub] - target[sub]) ** 2).mean()),
        )
    return dict(absolute=absolute, families=per_family)


@torch.no_grad()
def measure(model, start_rows, mask, dev, valid, bank, work, arm, final, initial_bias=None):
    raw = template.export(model)
    _, _, _, parts = template.decode(raw)
    bounds = probe.bounds(parts)
    roots, siblings, played = bank
    parents = probe.packed([dict(board=r['info']['board'], side=r['info']['side']) for r in roots])
    panels_in_order = [dev, valid, played, parents] + [r['rows'] for r in siblings]
    # Cast once. The historical wide summation uses int64 for totals.
    parts['rows'] = parts['rows'].astype(np.int16)
    all_scores, _ = probe.forward(parts, np.concatenate(panels_in_order))
    dv, va, fo, pa, *child = np.split(all_scores, np.cumsum(list(map(len, panels_in_order)))[:-1])
    path = work / 'parity' / (digest(raw) + '.nnue')
    parity = stack.native_parity(raw, work / 'parity', stack.ENGINES / 'mshogi')
    native = panels.probe(path, [dict(record=r['record'], depth=1, nodes=1, qscore=True) for r in roots])
    np.testing.assert_array_equal(pa, [r['static'] for r in native])
    sample = training.cap_per_family(valid, 8)
    x, b = chu.inputs(sample, chu.PIECE_SQUARE, 1)
    floating = model(torch.from_numpy(x), torch.from_numpy(b)).numpy()
    integer, _ = probe.forward(parts, sample)
    ranking = []
    mapped = mapping.piece_map('shogi')[0]
    for r, s in zip(siblings, child, strict=True):
        result = probe.ranking(r, s, s, None, mapped, 'shogi', False, None, None)
        # Keep distinct new effects rather than only the original pooled stratum.
        if r['children'] is not None:
            i, j = np.triu_indices(len(s), 1)
            truth = r['truth'][i] - r['truth'][j]
            delta = s[j] - s[i]
            parent = np.array(r['parent'])
            origins = [(a['action']['from'][1] - 1) * 12 + 12 - a['action']['from'][0] for a in r['children']]
            familiar = np.isin((parent[origins] - 1) % 41, list(mapped))
            for key, selected in [
                ('familiar', familiar),
                ('promotion', np.array([a['action']['promote'] for a in r['children']])),
                ('compound', np.array([len(a['action']['route']) == 2 for a in r['children']])),
            ]:
                sub = (selected[i] & selected[j]) if key == 'familiar' else (selected[i] | selected[j])
                result['groups'][key] = dict(
                    n=int(sub.sum()),
                    right=int((sub & (delta * truth > 0)).sum()),
                    wrong=int((sub & (delta * truth < 0)).sum()),
                    tied=int((sub & (delta == 0) & (truth != 0)).sum()),
                    judge_ties=int((sub & (truth == 0)).sum()),
                )
        ranking.append(result)
    info = dict(
        identity=digest(raw),
        bounds=bounds,
        fixture_parity=parity,
        archive_parity=len(pa),
        quantization_mae_cp=float(np.abs(floating - integer).mean()),
        quantization_max_cp=float(np.abs(floating - integer).max()),
        development=statistics(dv, dev),
        held=statistics(va, valid),
        forks=statistics(fo, played),
        ranking=ranking,
        activity=activations(
            model, start_rows, initial_bias if initial_bias is not None else model.bias, mask, sample
        ),
    )
    if final:
        info['tactics'] = panels.tactics(path, ('tactics',))
        info['authored'] = panels.authored(path)
    return info
