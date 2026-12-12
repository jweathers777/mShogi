"""Standard Shogi S1 bootstrap and development screen (doc-2, section 9.5)."""
import json
import struct
import subprocess
import sys

import numpy as np

from tools.experiments.core import digest, encode
from tools.learning import assets, shards, shogi_template, stack
from tools.learning.campaign import jobs, objects, operations

STORE = assets.BUCKET + '/shogi/mshogi.shogi.csa36.v1/sources/pilot-1351-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-135.1/pilot-v1'
APPROVAL = 'doc-2 revision 2 section 9.5, S1 cap US$15, first tranche US$80'
DECISIONS = [
    dict(kind='screen', key='screen/s1-a0-scale/round-0.json',
         sha256='f142a4ee21415c8822725eb73b3b2bf551e68b0d616ae98dc4eb4f4587b8648a'),
]


def reserve(store, cfg, work, index):
    count = cfg['training_families'] + cfg['screen_families']
    rows = [json.loads(line) for line in subprocess.check_output(
        [stack.ENGINES / 'selfplay', '--shogi-openings', str(count), str(cfg['seed'])],
        text=True).splitlines()]
    if len({r['family'] for r in rows}) != count:
        raise ValueError('duplicate counter-independent eight-ply family')
    screen = rows[:cfg['screen_families']]
    train = rows[cfg['screen_families']:]
    raw = b''.join(encode(r) for r in train)
    key = 'banks/training.jsonl'
    assets.put(store, key, raw)
    banks = dict(screen=objects.save(store, 'banks/screen.json', screen),
                 training=dict(key=key, sha256=digest(raw)))
    return objects.save(store, 'reservation.json', dict(banks=banks, seed=cfg['seed'],
                        training=len(train), screen=len(screen), prefix_plies=8))


def generate(store, cfg, work, index):
    """Retain the raw data. Exclude every held development root from training."""
    first, end = stack.games(cfg, index)
    shard, summary = stack.play_shard(store, cfg, work, first, end)
    header, records = shards.read(shard)
    raw = shard.read_bytes()
    name = f"shard-{cfg.get('first_shard', 0) + index:05}.bin"
    folder = 'datasets/' + cfg['dataset']
    raw_key = folder + '/raw/' + name
    assets.put(store, raw_key, raw)
    reserved = objects.fetch(store, cfg['screen'])
    held = np.concatenate([shogi_template.from_sfen(r['sfen_root']) for r in reserved])
    overlap = np.isin(shards.keys(records), shards.keys(held))
    if overlap.any():
        records = records[~overlap]
        header['positions'] = len(records)
        header['counts']['reserved_inputs_removed'] = int(overlap.sum())
        header['counts']['positions'] = len(records)
        meta = encode(header)
        raw = struct.pack('<8sII', shards.MAGIC, shards.VERSION, len(meta)) + meta + records.tobytes()
        key = folder + '/filtered/' + name
        assets.put(store, key, raw)
    else:
        key = raw_key
    return dict(summary, raw_key=raw_key, raw_sha256=digest(shard.read_bytes()),
                kept=len(records), removed=int(overlap.sum()), key=key, sha256=digest(raw))


def dataset(store, cfg, work, index):
    """Digest-bound ordered shard manifest with yield, family and diversity counts."""
    paths = []
    for i, ref in enumerate(cfg['parts']):
        raw = store.get(ref['key'])
        if digest(raw) != ref['sha256']:
            raise ValueError('Shogi shard digest mismatch')
        path = work / f'{i}.bin'
        path.write_bytes(raw)
        paths.append(path)
    headers, records = shards.dataset(paths)
    return objects.save(store, 'datasets/' + cfg['dataset'] + '/manifest.json',
                        dict(parts=cfg['parts'], reservation=cfg['reservation'],
                             settings=cfg['settings'], image=cfg['image'],
                             statistics=shards.statistics(records, headers)))


OPERATIONS = {name: op for name, op in operations.standard(sys.modules[__name__]).items()
              if name in ('screen', 'screen-result')}
OPERATIONS.update(reserve=reserve, generate=generate, dataset=dataset, speed=stack.speed, fit=stack.fit)

if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
