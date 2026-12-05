"""One final measurement of a formally qualified Chess export on its reserved test split."""

from array import array
from collections import Counter
import gzip

import torch

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, lifecycle, network, trainer
from .convergence import exported_scores
from .pv_fit import append_input, input_tensor


@torch.no_grad()
def score(store, work):
    result = decode(store.get('formal-result.json'))
    plan = decode(store.get('formal-plan.json'))
    if result['decision'] != 'H1' or result['candidate_generation'] != plan['candidate_generation']:
        raise ValueError('the frozen candidate must win formal qualification before test scoring')
    qualified = result['qualified_generation']
    remote = lifecycle.store()
    record = lifecycle.read_generation(work, qualified, remote)
    if (
        record['status'] != 'qualified'
        or record['candidate_generation'] != plan['candidate_generation']
        or record['match']
        != {**{k: v for k, v in result.items() if k != 'qualified_generation'}, 'settings': plan}
        or record['model']['sha256'] != plan['model']
    ):
        raise ValueError('registered qualification differs from the verified match')
    if store.exists('final-test.json'):
        saved = decode(store.get('final-test.json'))
        if saved['qualified_generation'] != qualified or saved['model'] != record['model']:
            raise ValueError('existing final test belongs to another qualified generation')
        return saved
    model = record['model']
    provenance, data = lifecycle.read_model_export(
        work, model['sha256'], model['export_id'], remote
    )
    selection = provenance['selection']
    spec, state = lifecycle.read_checkpoint(
        work, selection['training_id'], selection['checkpoint_step'], remote
    )
    if spec != provenance['training'] or spec['datasets'] != record['datasets']:
        raise ValueError('test corpus or checkpoint differs from the selected export')
    native = network.Network(network.read_model(data)[0].shape[1])
    native.load_state_dict(state['model'])
    if network.export(native) != data:
        raise ValueError('selected checkpoint does not reproduce the qualified integer export')

    # The split is untouched until all model and qualification checks above pass.
    datasets = assets.cloud(network.GAME, network.PROFILE)
    sources = record['datasets']
    if not sources or len(set(sources)) != len(sources):
        raise ValueError('expected unique dataset lineage')
    manifests = {s: assets.checked_manifest(datasets.get(f'{s}/manifest.json'), s) for s in sources}
    if any(p not in manifests for m in manifests.values() for p in m['parents']):
        raise ValueError('incomplete test dataset ancestry')
    rows = 0
    families = Counter()
    family_loss, family_brier = Counter(), Counter()
    totals = Counter()
    source_counts = Counter()
    min_cp, max_cp = None, None
    predicted = []
    for identity, manifest in manifests.items():
        for shard in manifest['shards']['test']:
            blob = datasets.get(f"{identity}/{shard['name']}")
            if digest(blob) != shard['sha256'] or len(blob) != shard['bytes']:
                raise ValueError('test shard verification failed')
            samples = [decode(line) for line in gzip.decompress(blob).splitlines()]
            if len(samples) != shard['rows']:
                raise ValueError('test row count differs from the retained manifest')
            for offset in range(0, len(samples), 512):
                batch = samples[offset : offset + 512]
                inputs = array('h')
                for item in batch:
                    append_input(inputs, item['inputs'])
                scores = exported_scores(data, input_tensor(inputs))
                probs = trainer._soft_labels(scores.double()).tolist()
                teachers = trainer._soft_labels(
                    torch.tensor([r['teacher_cp'] for r in batch], dtype=torch.float64)
                ).tolist()
                for row, cp, prob, teacher in zip(
                    batch, scores.tolist(), probs, teachers, strict=True
                ):
                    outcome = row['result_to_move']
                    blended = (prob - (0.75 * teacher + 0.25 * outcome)) ** 2
                    brier = (prob - outcome) ** 2
                    family = row['family']
                    families[family] += 1
                    family_loss[family] += blended
                    family_brier[family] += brier
                    totals.update(
                        dict(
                            blended_mse=blended,
                            outcome_brier=brier,
                            teacher_mse=(prob - teacher) ** 2,
                        )
                    )
                    source_counts[row['game_id'].split('-')[0]] += 1
                    min_cp = cp if min_cp is None else min(min_cp, cp)
                    max_cp = cp if max_cp is None else max(max_cp, cp)
                    predicted.append(cp)
                    rows += 1
    if not rows:
        raise ValueError('empty sealed test')
    outcome = dict(
        qualified_generation=qualified,
        model=model,
        selection=selection,
        datasets=sources,
        rows=rows,
        families=len(families),
        source_rows=dict(source_counts),
        row_metrics={k: v / rows for k, v in totals.items()},
        family_blended_mse=sum(family_loss[f] / n for f, n in families.items()) / len(families),
        family_outcome_brier=sum(family_brier[f] / n for f, n in families.items()) / len(families),
        min_cp=min_cp,
        max_cp=max_cp,
        prediction_sha256=digest(encode(predicted)),
    )
    assets.put(store, 'final-test.json', encode(outcome))
    return outcome
