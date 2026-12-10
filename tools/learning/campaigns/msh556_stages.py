"""MSH-55.6, Chess data and architecture stages of doc-2 revision 2."""

import gzip
import struct
import sys

from tools.experiments.core import digest, encode
from tools.experiments.gcp import GCSStore
from tools.learning import assets, stack, template
from tools.learning.campaign import families, jobs, objects, operations
from . import msh555, msh556, msh556_leaves

STORE = msh555.ROOT + '/sources/self-improvement-556-stages-v1'
EVIDENCE = msh556.EVIDENCE + '/stages-v1'
APPROVAL = stack.APPROVAL
SEED = 55603
ORIGINAL = dict(key='openings-extension.json.gz',
                sha256='30eb44aeb7e81421f1a2aacc91a7c1adb689abed4b05f6fc92c9b7a701ed8cd2')
MARCH = dict(key='inputs/march.json.gz', sha256=msh556_leaves.APPROVED['march_coordinates'])
# Per source. Keep a separate stage-2 bank so that the stage-1 leader can
# play the new candidates there. The scale probes share their own bank.
QUOTAS = dict(selfplay=2048, stage1=96, stage2=192, coupling=192,
              confirmation=192, regression=192, spares=64)
RULES = dict(confirmation=lambda score, se: 'pass' if score >= 0.515 else 'stop',
             regression=msh556_leaves.regression,
             **{f'scale-{p}': lambda score, se: 'measured' for p in (85, 115)})
# Add each stored round or clock here when its result is available.
DECISIONS = []


def scaled(data, percent):
    """Scale quantized output weights in integer arithmetic, nearest ties away."""
    import numpy as np
    shape, profile, feature_map, parts = template.decode(data)
    for name in ('head', 'head_bias', 'bypass'):
        x = parts[name]
        y = np.sign(x) * ((np.abs(x) * percent + 50) // 100)
        limits = np.iinfo(np.int16 if name == 'head' else np.int32)
        if np.any((y < limits.min) | (y > limits.max)):
            raise ValueError('scaled readout exceeds the exported weight range')
        parts[name] = y
    return template.encode(shape, profile, feature_map, parts)


def reserve(store, cfg, work, index):
    operations.single(cfg)
    previous = GCSStore(msh556_leaves.STORE)
    bootstrap = GCSStore(msh555.STORE)
    prior = objects.get(previous, 'reservation.json')
    exposed = families.ledger(previous, [*msh556_leaves.EXPOSURE, prior['past_study']])
    raw = bootstrap.get(prior['historical']['key'])
    if digest(raw) != prior['historical']['sha256']:
        raise ValueError('classical input alias digest mismatch')
    aliases = gzip.decompress(raw)
    if len(aliases) % 33:
        raise ValueError('invalid historical input role table')
    exposed.update(aliases[i:i + 32].hex() for i in range(0, len(aliases), 33))
    original = objects.fetch(bootstrap, ORIGINAL)
    formal = objects.get(previous, 'formal/catalog.json.gz')['qualification']
    if len(formal) != 3200:
        raise ValueError('incomplete formal catalog')
    # Re-encode the reserved starts: earlier catalogs can have family IDs
    # without explicit model-input roots or eight-ply prefixes.
    earlier = original['starts'] + formal
    families.annotate(earlier)
    candidates = [dict(id=f'human-2013-03-{i}', source='human', moves=m)
                  for i, m in enumerate(objects.fetch(previous, MARCH)['moves'])]
    # These are deterministic legal 16-ply lines from the earlier pool. Only
    # unused families qualify. No game or label was used to order the pool.
    for i in range(8):
        candidates.extend(objects.get(previous, f'pool/legal-{i}.json.gz'))
    families.annotate(candidates)
    families.link(earlier, candidates)
    exposed.update(r[key] for r in earlier for key in ('root', 'prefix', 'family'))
    balanced = {}

    def eligible(role, row):
        if role == 'selfplay':
            return True
        if row['id'] not in balanced:
            balanced[row['id']] = families.balance(row)
        if balanced[row['id']] is not None:
            row['screen_score'] = balanced[row['id']]
            return True
        return False

    banks = families.reserve(candidates, exposed, QUOTAS, ('human', 'legal'),
                             lambda r: objects.rank(SEED, r['id']), eligible)
    refs = {name: objects.save(store, f'banks/{name}.json.gz', rows)
            for name, rows in banks.items()}
    lines = b''.join(encode(dict(moves=r['moves'])) for r in banks['selfplay'])
    key = 'banks/selfplay.jsonl'
    assets.put(store, key, lines)
    f1 = (stack.MODELS / f'{stack.F1}.nnue').read_bytes()
    if digest(f1) != stack.F1:
        raise ValueError('bundled F1 digest mismatch')
    probes = {}
    for percent in (85, 115):
        data = scaled(f1, percent)
        sha = digest(data)
        key_model = f'models/{sha}.nnue'
        assets.put(store, key_model, data)
        probes[str(percent)] = dict(key=key_model, model=sha)
    result = dict(banks=refs, sizes={k: len(v) for k, v in banks.items()},
                  openings=dict(key=key, sha256=digest(lines)), source=MARCH,
                  exposure_keys=len(exposed), formal_families=len(formal), seed=SEED,
                  balance_checked=len(balanced), scales=probes, parent=stack.F1)
    return objects.save(store, 'reservation.json', result)


CLASSICAL_CORPUS = '46a000109b9bf46b0a48164873cac1d7efb8cdaf036f91d1264a5341407cf3c3'
RECORD = struct.Struct('<Q16sBBhHII')


def pack_classical(row, line, game):
    """Recover the absolute board from the two validated mover-relative halves."""
    mover, opponent = row['inputs']
    side = {'white': 0, 'black': 1}[row['side']]
    if not 1 <= len(mover) <= 32 or any(not 0 <= i < 768 for i in mover):
        raise ValueError('invalid classical sparse board')
    if opponent != sorted(((i + 384) % 768) ^ 56 for i in mover):
        raise ValueError('inconsistent opponent perspective')
    occupancy = 0
    pieces = bytearray(16)
    for n, (square, code) in enumerate(sorted(((i % 64) ^ (side * 56),
                                                ((i // 64) + side * 6) % 12) for i in mover)):
        mask = 1 << square
        if occupancy & mask:
            raise ValueError('two pieces on the same square')
        occupancy |= mask
        pieces[n // 2] |= code << (4 * (n % 2))
    result = {0: 0, 0.5: 1, 1: 2}[row['result_to_move']]
    return RECORD.pack(occupancy, pieces, side, result, row['teacher_cp'], row['ply'], line, game)


def convert(store, cfg, work, index):
    """Pack only the original training and validation roles, through all parents."""
    import numpy as np
    from tools.learning import chess_template, shards
    operations.single(cfg)
    remote = assets.cloud('chess', chess_template.PROFILE)
    manifests = {}

    def visit(identity):
        if identity not in manifests:
            manifest = assets.checked_manifest(remote.get(f'{identity}/manifest.json'), identity)
            if (manifest['profile'], manifest['encoding']) != (chess_template.PROFILE,
                                                               chess_template.PIECE_SQUARE):
                raise ValueError('unexpected classical feature map')
            for parent in manifest['parents']:
                visit(parent)
            manifests[identity] = manifest

    visit(CLASSICAL_CORPUS)
    games, lines, roles, refs = {}, {}, {}, {}
    for part in ('train', 'validation'):
        body = bytearray()
        first = len(games)
        for identity, manifest in manifests.items():
            for descriptor in manifest['shards'][part]:
                data = remote.get(f"{identity}/{descriptor['name']}")
                for row in assets.shard_rows(descriptor, data):
                    family = row['family']
                    if roles.setdefault(family, part) != part:
                        raise ValueError('an original family occurs in both splits')
                    game = games.setdefault((identity, row['game_id']), len(games))
                    line = lines.setdefault(family, len(lines))
                    body.extend(pack_classical(row, line, game))
        n = len(body) // RECORD.size
        header = dict(profile=chess_template.PROFILE, packing=shards.CHESS_PACKING,
                      record_bytes=RECORD.size, positions=n, games=[first, len(games)],
                      openings=len(lines), counts=dict(positions=n), source=CLASSICAL_CORPUS,
                      part=part, evaluator='mshogi.chess.classical-texel.v2',
                      nodes=None, random_plies=None, max_plies=None, seed=None)
        meta = encode(header)
        data = struct.pack('<8sII', shards.MAGIC, shards.VERSION, len(meta)) + meta + body
        key = f'datasets/classical-original/{part}.bin'
        assets.put(store, key, data)
        refs[part] = dict(key=key, sha256=digest(data), positions=n,
                          games=len(np.unique(np.frombuffer(body, shards.CHESS)['game'])))
    mapping = objects.save(store, 'datasets/classical-original/identities.json.gz',
                           dict(games=list(games), families=list(lines)))
    return objects.save(store, 'datasets/classical-original/manifest.json',
                        dict(source=CLASSICAL_CORPUS, lineage=list(manifests),
                             splits=refs, identities=mapping))


OPERATIONS = dict(stack.OPERATIONS, **operations.standard(sys.modules[__name__]),
                  reserve=reserve, convert=convert)


if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
