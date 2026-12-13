"""Approved 128M-position Chess comparison with fixed optimizer-work attribution."""
import json
import math
import sys

from tools.experiments.core import digest
from tools.experiments.gcp import GCSStore
from tools.learning import assets, stack
from tools.learning.campaign import estimate, families, jobs, matches, objects, operations
from . import msh555, msh556_stage3 as scale3, msh556_stages

STORE = msh556_stages.STORE
EVIDENCE = msh556_stages.EVIDENCE
APPROVAL = 'Chess stage 4, 128M eligible positions, US$20, approved by John on 2026-12-12 at 8a5c66e'
DECISIONS = [
    dict(kind='fixed-comparison', key='gates/stage4.json',
         sha256='be471f557e627cf0846402dfdd0880a7c49dee9cedb4f5206d9cf6da8d6868e3'),
]


def save_bytes(store, key, data):
    assets.put(store, key, data)
    return dict(key=key, sha256=digest(data))


def fetch_bytes(store, ref):
    data = store.get(ref['key'])
    if digest(data) != ref['sha256']:
        raise ValueError(f"object digest mismatch: {ref['key']}")
    return data


def path_protection(store, cfg, work, index):
    import numpy as np
    from tools.learning import shards
    operations.single(cfg)
    stage3_audit = objects.fetch(store, cfg['stage3_bank_audit'])
    stage3 = stage3_audit['bank']
    prior, candidates, _, roles = scale3.opening_history(store, [stage3])
    new = {r['family'] for r in roles[stage3['key']]}
    old = {r['family'] for name, rows in roles.items() if name != stage3['key'] for r in rows}
    if old & new or len(new) != 256 or len(roles['formal']) != 3200:
        raise ValueError('incorrect protected family identities')
    paths, new_paths = set(), set()
    linked = {}
    targets = old | new
    members = [r for r in prior + candidates if r['family'] in targets]
    for row, positions in msh556_stages.path_inputs(members):
        keys = set()
        raw = b''.join(msh556_stages.pack_classical(dict(inputs=inputs, side='white',
                       result_to_move=0.5, teacher_cp=0, ply=0), 0, 0) for inputs in positions)
        keys.update(shards.keys(np.frombuffer(raw, shards.CHESS)).tolist())
        paths.update(keys)
        linked.setdefault(row['family'], set()).update(k.hex() for k in keys)
        if row['family'] in new:
            new_paths.update(keys)
    if len(new_paths) != stage3_audit['selected_family_path_identities']:
        raise ValueError('Stage 3 linked-family path identities differ')
    membership = objects.save(store, 'banks/stage4-protection-members.json.gz', dict(
        roles={name: [dict(id=r['id'], family=r['family']) for r in rows] for name, rows in roles.items()},
        paths={family: sorted(keys) for family, keys in linked.items()}))
    return objects.save(store, 'banks/stage4-training-protection.json', dict(
        stage3_bank=stage3, formal_entries=len(roles['formal']), previous_families=len(old), membership=membership,
        roles={name: len(rows) for name, rows in roles.items()},
        stage3_families=len(new), all_path_keys=len(paths), stage3_path_keys=len(new_paths),
        all_paths=save_bytes(store, 'banks/stage4-protection.bin', b''.join(sorted(paths))),
        stage3_paths=save_bytes(store, 'banks/stage3-protection.bin', b''.join(sorted(new_paths)))))


def common_panel(store, cfg, work, index):
    """First 16,384 distinct held-line boards in the frozen 64M stream."""
    import numpy as np
    from tools.learning import fit, shards
    operations.single(cfg)
    corpus = objects.fetch(store, cfg['carry_dataset'])
    fit_report = objects.fetch(store, cfg['carry_fit'])
    if (corpus['prefix'] != 64_000_000 or fit_report['spec']['shards'] !=
            [r['sha256'] for r in corpus['shards']] or
            fit_report['spec']['config']['validation_unit'] != 'line'):
        raise ValueError('the panel needs the fitted 64M corpus')
    size = 16384
    seen, kept = set(), []
    scanned = 0
    for part in corpus['shards']:
        (work / 'shard.bin').write_bytes(fetch_bytes(store, part))
        _, records = shards.read(work / 'shard.bin')
        records = records[:corpus['prefix'] - scanned]
        scanned += len(records)
        held = records[fit.held_out(records['line'], fit_report['spec']['config']['validation_modulus'])]
        for row, key in zip(held, shards.keys(held).tolist(), strict=True):
            if key not in seen:
                seen.add(key)
                kept.append(row.tobytes())
                if len(seen) == size:
                    break
        if len(seen) == size:
            break
    if len(seen) != size:
        raise ValueError('insufficient distinct held inputs')
    data = b''.join(kept)
    return objects.save(store, 'panels/stage4-common.json', dict(carry_dataset=cfg['carry_dataset'],
        carry_fit=cfg['carry_fit'], positions=size, distinct_inputs=len(seen),
        held_lines=len(np.unique(np.frombuffer(data, shards.CHESS)['line'])),
        rows=save_bytes(store, 'panels/stage4-common.bin', data)))


def controlled_fit(store, cfg, work, index):
    """One trajectory. The one-epoch preflight persists the state for the 12-hour fit."""
    import resource
    import time
    import numpy as np
    from tools.learning import fit, shards
    operations.single(cfg)
    dataset = objects.fetch(store, cfg['dataset'])
    carry = objects.fetch(store, cfg['carry_fit'])
    panel_meta = objects.fetch(store, cfg['panel'])
    panel = np.frombuffer(fetch_bytes(store, panel_meta['rows']), shards.CHESS)
    trajectory = dict(decay_updates=1_970_272, matched_update=1_908_701)
    if (dataset['prefix'] != 128_000_000 or dataset['nested_prefix']['manifest'] != panel_meta['carry_dataset']
            or carry['selected']['epoch'] != 31 or carry['spec']['config']['positions'] != 64_000_000
            or carry['spec']['config']['initialize_from'] is not None
            or 31 * math.ceil(carry['spec']['train'] / carry['spec']['config']['batch_size']) != 1_908_701):
        raise ValueError('invalid controlled fit lineage')
    config = dict(carry['spec']['config'], positions=dataset['prefix'], shards=[])
    if not fit.held_out(panel['line'], config['validation_modulus']).all():
        raise ValueError('common panel has a training line')
    begin = time.monotonic()
    for i, part in enumerate(dataset['shards']):
        path = work / f'shard-{i:05}.bin'
        path.write_bytes(fetch_bytes(store, part))
        config['shards'].append(str(path))
    download = time.monotonic() - begin
    out = work / 'fit'
    out.mkdir()
    prefix = 'fits/stage4-shallow-a0-scratch/'
    restore = cfg.get('resume_checkpoint')
    if restore:
        saved = objects.fetch(store, restore)
        if saved['dataset'] != cfg['dataset'] or saved['trajectory'] != trajectory:
            raise ValueError('remote resume point belongs to a different fit')
        (out / 'latest.pt').write_bytes(fetch_bytes(store, saved['checkpoint']))
    def publish(folder, entry):
        name = entry['model']
        data = (folder / name).read_bytes()
        model_ref = save_bytes(store, prefix + name, data)
        if not name.endswith(model_ref['sha256'] + '.nnue'):
            raise ValueError('invalid exported model name')
        parity = stack.native_parity(data, work / 'models', stack.ENGINES / 'mshogi')
        cp = (folder / 'latest.pt').read_bytes()
        step = entry['updates']
        state_ref = save_bytes(store, prefix + f'checkpoints/{step:09}-{digest(cp)}.pt', cp)
        record = dict(dataset=cfg['dataset'], trajectory=trajectory, model=model_ref,
                      checkpoint=state_ref, updates=step, examples_seen=entry['examples_seen'],
                      epoch=entry['epoch'], native_parity_positions=parity, panel=cfg['panel'])
        objects.save(store, prefix + f'steps/{step:09}.json', record)
        print(json.dumps(dict(checkpoint_update=step, peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)), flush=True)
    stats = fit.fit(config, out, resume=bool(restore), trajectory=trajectory, checkpoint=publish,
                    stop_epoch=cfg.get('stop_epoch'), audited_data=dataset['statistics'], held_panel=panel)
    if stats['spec']['runtime'] != carry['spec']['runtime']:
        raise ValueError('Stage 4 fit runtime differs from Stage 3')
    final = stats['history'][-1]
    ref = objects.save(store, prefix + ('fit.json' if stats['complete'] else 'preflight.json'), stats)
    checkpoint_key = prefix + f'steps/{final["updates"]:09}.json'
    checkpoint_ref = dict(key=checkpoint_key, sha256=digest(store.get(checkpoint_key)))
    return dict(report=ref, checkpoint=checkpoint_ref, download_seconds=download,
                elapsed_seconds=time.monotonic() - begin, peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                epoch=final['epoch'], updates=final['updates'], examples_seen=final['examples_seen'],
                held_panel_positions=len(panel), held_panel_verified=True)


def register(store, cfg, work, index):
    operations.single(cfg)
    report = objects.fetch(store, cfg['fit'])
    source = objects.fetch(store, cfg['fit_settings'])
    dataset = objects.fetch(store, source['dataset'])
    carry = objects.fetch(store, cfg['carry'])['scale']
    if (carry['model'] != '0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49'
            or digest(store.get(carry['key'])) != carry['model'] or not report['complete']
            or report['spec']['positions'] != dataset['prefix']
            or report['spec']['shards'] != [r['sha256'] for r in dataset['shards']]):
        raise ValueError('invalid fixed-comparison lineage')
    train = report['spec']['train']
    full_updates = 32 * math.ceil(train / report['spec']['config']['batch_size'])
    players = dict(carry=carry)
    for name, point, expected, criterion in (
            ('matched', report['matched'], 1_908_701, 'predeclared matched optimizer update'),
            ('full', report['selected'], full_updates, 'predeclared end of epoch 32')):
        if point['updates'] != expected:
            raise ValueError('declared checkpoint does not match the stored cursor')
        step = objects.get(store, f'fits/stage4-shallow-a0-scratch/steps/{expected:09}.json')
        if (step['updates'] != expected or step['dataset'] != source['dataset']
                or step['native_parity_positions'] < 1 or not step['model']['key'].endswith('/' + point['model'])):
            raise ValueError('registered export differs from verified optimizer checkpoint')
        data = fetch_bytes(store, step['model'])
        ancestry = dict(datasets=[source['dataset']['sha256']], config=dict(parent_generation=msh555.F1),
                        source=STORE, fit=cfg['fit_settings'], corpus=source['dataset'], report=cfg['fit'],
                        checkpoint=step['checkpoint'])
        select = dict(criterion=criterion, updates=expected, epoch=point['epoch'],
                      examples_seen=point['examples_seen'])
        origin = dict(source=STORE, training=cfg['fit_settings'], stage='stage4', shape='A0',
                      initialize_from=None, checkpoint=name, updates=expected)
        players[name] = msh556_stages.register_model(work, step['model']['key'], data, ancestry, select, origin)
    return objects.save(store, 'candidates/stage4.json', players)


def learning_curves(store, cfg, work, index):
    """Diagnostic loss on a frozen common panel, from each integer export."""
    import numpy as np
    import torch
    from tools.learning import chess_template, fit, shards, template
    operations.single(cfg)
    panel = objects.fetch(store, cfg['panel'])
    rows = np.frombuffer(fetch_bytes(store, panel['rows']), shards.CHESS)
    inputs, buckets = shards.inputs(rows, chess_template.PIECE_SQUARE, 1)
    cases = [(a[a < 768].tolist(), b[b < 768].tolist(), int(k))
             for (a, b), k in zip(inputs, buckets, strict=True)]
    curves = {}
    for arm, ref in cfg['reports'].items():
        report = objects.fetch(store, ref)
        spec = report['spec']
        config = spec['config']
        targets = fit.tensors(rows, config)[2].numpy().astype(np.float64)
        steps = math.ceil(spec['train'] / config['batch_size'])
        history = list(report['history'])
        if arm == '128M' and report['matched']['updates'] not in {r['updates'] for r in history}:
            history.append(report['matched'])
        points = []
        for entry in history:
            if entry.get('model'):
                key = ref['key'].rsplit('/', 1)[0] + '/' + entry['model']
                data = store.get(key)
                if not key.endswith('-' + digest(data) + '.nnue'):
                    raise ValueError('learning-curve export digest mismatch')
            else:
                # The earlier run saved its initial loss and its seed. Recreate
                # epoch zero and verify it against the new scratch initialization.
                torch.manual_seed(config['seed'])
                model = chess_template.make(config['width'], config['feature_map'], activation=config['activation'],
                    output_buckets=config['output_buckets'], bypass=config['bypass'])
                model.constrain()
                data = template.export(model)
                initial = objects.get(store, 'fits/stage4-shallow-a0-scratch/steps/000000000.json')
                if digest(data) != initial['model']['sha256']:
                    raise ValueError('scratch initializations differ')
            cp = np.asarray(template.integer_scores(data, cases), dtype=np.float64)
            prediction = 1 / (1 + np.exp(-cp * fit.LOG_ODDS_PER_CP * config['score_scale']))
            points.append(dict(epoch=entry['epoch'], updates=entry.get('updates', steps * entry['epoch']),
                examples_seen=entry.get('examples_seen', spec['train'] * entry['epoch']),
                held_loss=entry['validation_loss'], common_held_loss=float(np.mean((prediction - targets) ** 2)),
                model=digest(data)))
        curves[arm] = sorted(points, key=lambda x: x['updates'])
    return objects.save(store, 'reports/stage4-learning-curves.json', dict(panel=cfg['panel'],
                        reports=cfg['reports'], curves=curves, common_evaluation='integer template centipawns'))


def fixed_protocol(store, cfg):
    bank = objects.get(store, 'banks/stage4-audit.json')['bank']
    players = dict(objects.get(store, 'candidates/stage4.json'), F1=dict(model=stack.F1))
    if (cfg['candidates'] != ['carry', 'matched', 'full'] or cfg['opponent'] != 'F1'
            or cfg['clock'] != '60+0.6' or cfg.get('nodes') or cfg['slots'] != 2 or cfg['tasks'] != 8
            or cfg['first'] not in (0, 64, 128) or cfg['end'] != cfg['first'] + 64
            or cfg['series'] != 'msh556-s4-fixed' or cfg['bank'] != bank or cfg['players'] != players):
        raise ValueError('incorrect fixed Stage 4 block or registered identities')
    return {k: cfg[k] for k in ('series', 'bank', 'players', 'opponent', 'candidates', 'clock', 'slots', 'image')}


def fixed_match(store, cfg, work, index):
    fixed_protocol(store, cfg)
    return matches.run(store, GCSStore(EVIDENCE), cfg, work, index)


def fixed_result(store, cfg, work, index):
    operations.single(cfg)
    run = objects.fetch(store, cfg['match'])
    if run['operation'] != 'fixed_match':
        raise ValueError('expected a Stage 4 fixed block')
    protocol = fixed_protocol(store, run)
    evidence = GCSStore(EVIDENCE)
    tables = {n: matches.read(store, evidence, run, n) for n in run['candidates']}
    return objects.save(store, f"fixed/stage4/block-{run['first'] // 64}.json.gz",
                        dict(settings=cfg['match'], protocol=protocol, first=run['first'], end=run['end'], tables=tables))


def fixed_evidence(blocks):
    names = ('carry', 'matched', 'full')
    tables = {name: [] for name in names}
    if len(blocks) != 3:
        raise ValueError('all three planned blocks are required')
    for i, block in enumerate(blocks):
        if block['protocol'] != blocks[0]['protocol']:
            raise ValueError('fixed blocks have different experimental settings')
        if (block['first'], block['end']) != (64 * i, 64 * (i + 1)) or set(block['tables']) != set(names):
            raise ValueError('fixed blocks are missing or out of order')
        for name in names:
            rows = block['tables'][name]
            if [r['i'] for r in rows] != list(range(block['first'], block['end'])):
                raise ValueError('incomplete fixed block')
            tables[name].extend(rows)
    common = []
    for i, rows in enumerate(zip(*(tables[n] for n in names), strict=True)):
        if len({(r['family'], r['opening'], estimate.source(r)) for r in rows}) != 1:
            raise ValueError('the three arms require aligned families')
        if all(r['pair_score'] is not None for r in rows):
            common.append(i)
    if any(len({r['configuration_sha256'] for r in rows}) != 1 for rows in tables.values()):
        raise ValueError('an arm used different match configurations across blocks')
    reference = tables['carry']
    if (len({r['family'] for r in reference}) != 192
            or [estimate.source(r) for r in reference] != ['human', 'legal'] * 96):
        raise ValueError('fixed bank must contain 192 distinct source-balanced families')
    admitted = {n: [tables[n][i] for i in common] for n in names}
    contrasts = {}
    for name, left, right in [('full_minus_carry', 'full', 'carry'), ('matched_minus_carry', 'matched', 'carry'),
                              ('full_minus_matched', 'full', 'matched')]:
        result = scale3.paired_evidence(admitted[right], admitted[left])
        result['arms'] = {left: result['arms']['scale'], right: result['arms']['carry']}
        contrasts[name] = result
    arms = {n: dict(overall=estimate.strength(rows),
                    sources={k: estimate.strength(v) for k, v in estimate.by_source(rows).items()})
            for n, rows in tables.items()}
    recommend = 'full' if contrasts['full_minus_carry']['gain']['interval'][0] > 0 else 'carry'
    return dict(common=len(common), families=192, total_pairs=576, arms=arms, contrasts=contrasts,
                primary='full_minus_carry', confirmation_candidate=recommend)


def complete(store, cfg, work, index):
    operations.single(cfg)
    blocks = [objects.fetch(store, ref) for ref in cfg['blocks']]
    return objects.save(store, 'gates/stage4.json', dict(fixed_evidence(blocks), blocks=cfg['blocks']))


OPERATIONS = dict(generate=stack.generate, path_protection=path_protection, common_panel=common_panel,
                  dataset_audit=msh556_stages.dataset_audit, reserve=scale3.reserve, controlled_fit=controlled_fit,
                  register=register, learning_curves=learning_curves, fixed_match=fixed_match,
                  fixed_result=fixed_result, complete=complete)


if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
