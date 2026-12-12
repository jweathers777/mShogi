"""Approved 128M-position Chess comparison with fixed optimizer-work attribution."""
import json
import sys

from tools.experiments.core import digest
from tools.experiments.gcp import GCSStore
from tools.learning import assets, stack
from tools.learning.campaign import families, jobs, objects, operations
from . import msh556_leaves, msh556_stage3 as scale3, msh556_stages

STORE = msh556_stages.STORE
EVIDENCE = msh556_stages.EVIDENCE
APPROVAL = 'Chess stage 4, 128M eligible positions, US$20, approved by John on 2026-12-12 at 8a5c66e'
DECISIONS = []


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
    previous = GCSStore(msh556_leaves.STORE)
    formal = objects.get(previous, 'formal/catalog.json.gz')['qualification']
    protected = list(formal)
    for name in ('reservation.json', 'reservation-v2.json'):
        for role, ref in objects.get(store, name)['banks'].items():
            if role != 'selfplay':
                protected.extend(objects.fetch(store, ref))
    stage3_audit = objects.fetch(store, cfg['stage3_bank_audit'])
    stage3 = objects.fetch(store, stage3_audit['bank'])
    prior, candidates, _, _ = scale3.opening_history(store, [stage3_audit['bank']])
    families.annotate(protected + stage3)
    families.link(prior + candidates, protected + stage3)
    old = {r['family'] for r in protected}
    new = {r['family'] for r in stage3}
    if old & new or len(new) != 256 or len(formal) != 3200:
        raise ValueError('incorrect protected family identities')
    paths, new_paths = set(), set()
    targets = old | new
    members = [r for r in prior + candidates if r['family'] in targets]
    for row, positions in msh556_stages.path_inputs(members):
        keys = set()
        raw = b''.join(msh556_stages.pack_classical(dict(inputs=inputs, side='white',
                       result_to_move=0.5, teacher_cp=0, ply=0), 0, 0) for inputs in positions)
        keys.update(shards.keys(np.frombuffer(raw, shards.CHESS)).tolist())
        paths.update(keys)
        if row['family'] in new:
            new_paths.update(keys)
    if len(new_paths) != stage3_audit['selected_family_path_identities']:
        raise ValueError('Stage 3 linked-family path identities differ')
    return objects.save(store, 'banks/stage4-training-protection.json', dict(
        stage3_bank=stage3_audit['bank'], formal_entries=len(formal), previous_families=len(old),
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
            or carry['spec']['config']['initialize_from'] is not None):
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
                    stop_epoch=cfg.get('stop_epoch'), audited_data=dataset['statistics'])
    if stats['spec']['runtime'] != carry['spec']['runtime']:
        raise ValueError('Stage 4 fit runtime differs from Stage 3')
    final = stats['history'][-1]
    ref = objects.save(store, prefix + ('fit.json' if stats['complete'] else 'preflight.json'), stats)
    checkpoint_key = prefix + f'steps/{final["updates"]:09}.json'
    checkpoint_ref = dict(key=checkpoint_key, sha256=digest(store.get(checkpoint_key)))
    return dict(report=ref, checkpoint=checkpoint_ref, download_seconds=download,
                elapsed_seconds=time.monotonic() - begin, peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                epoch=final['epoch'], updates=final['updates'], examples_seen=final['examples_seen'])


OPERATIONS = dict(generate=stack.generate, path_protection=path_protection, common_panel=common_panel,
                  dataset_audit=msh556_stages.dataset_audit, reserve=scale3.reserve, controlled_fit=controlled_fit)


if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
