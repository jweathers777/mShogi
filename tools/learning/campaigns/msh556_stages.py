"""MSH-55.6, Chess data and architecture stages of doc-2 revision 2."""

import gzip
import json
import struct
import sys

from tools.experiments.core import digest, encode
from tools.experiments.gcp import GCSStore
from tools.learning import assets, stack, template
from tools.learning.campaign import estimate, families, jobs, objects, operations, screen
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
             **{f'scale-{p}{suffix}': lambda score, se: 'measured'
                for p in (85, 115) for suffix in ('', '-v2')})
DECISIONS = [
    dict(kind='screen', key='screen/msh556-s1-screen/round-0.json',
         sha256='9f59add3cf5f9a85f4261d06c4611093959723ae9e81b195d565baa84a6c2e09'),
    dict(kind='clock', key='clocks/scale-85.json', rule='scale-85',
         sha256='c28f6ecb77610eacbd01559712a7bf4639399ece29ad4ada87c40fd611dcd9fe'),
    dict(kind='clock', key='clocks/scale-115.json', rule='scale-115',
         sha256='0d738dbc8d25021507b9c1c9e7a76170a62aa657bc32cae522d65181f19b211f'),
    dict(kind='screen', key='screen/msh556-s1-screen/round-1.json',
         sha256='1f4ddd360f1b0a93b762184951a5163e314f0cdcce2066141cc9849b860ca2b1'),
    dict(kind='screen', key='screen/msh556-s1-screen/round-2.json',
         sha256='ae6c9ba5026db155974b8407b871fdeaaf276c216af34eb10b2c389ac63bcc1c'),
    dict(kind='clock', key='clocks/scale-85-v2.json', rule='scale-85-v2',
         sha256='bfb1850e2d10c184017f640eeff377a0451bbcd3830198aecf923064d9017454'),
    dict(kind='clock', key='clocks/scale-115-v2.json', rule='scale-115-v2',
         sha256='dc28a03d5d2048a33828cb3f2f136473c16af1cb4c70408a304af48f1fdf35d0'),
    dict(kind='screen', key='screen/msh556-s1v2-screen/round-0.json',
         sha256='aa4afc8d2eb150a6779efe4c5c3aaae3d7c4db7c30a1d25c18b962bc372db432'),
    dict(kind='screen', key='screen/msh556-s1v2-screen/round-1.json',
         sha256='097f33d60fbd6274f7ab77cbffcb3438a8446b34bf0acecc0dd404644918bc4d'),
    dict(kind='screen', key='screen/msh556-s1v2-screen/round-2.json',
         sha256='a05d4d61d09a3897f7b5360feb05eeaf3ff757923de72bc9e965dfb8e0a00154'),
    dict(kind='screen', key='screen/msh556-s2-screen/round-0.json',
         sha256='35cc9eeb116c46d8cb19a468592aaf6cdff38345cfc4eebbd7c69658079715d5'),
    dict(kind='screen', key='screen/msh556-s2-screen/round-1.json',
         sha256='0add8cabca900c286a6156d768ca8efa500f7d323986f40b1befec06c9cb1f49'),
]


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


def opening_pool():
    """Load and link the common Chess opening pool and its prior exposures."""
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
    formal_keys = {r[k] for r in formal for k in ('root', 'prefix', 'family') if r.get(k)}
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
    return previous, prior, original, formal, formal_keys, candidates, exposed


def reserve(store, cfg, work, index):
    operations.single(cfg)
    previous, prior, original, formal, formal_keys, candidates, exposed = opening_pool()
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

    if 'repair' in cfg:
        formal_keys.update(r[k] for r in formal for k in ('root', 'prefix', 'family'))
        return repair_banks(store, previous, prior, original, formal_keys, cfg, candidates, exposed, eligible)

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


def path_inputs(rows):
    """Model inputs after every opening ply, in trajectory order."""
    import mshogi_learning as native
    from tools.learning import generate
    for batch in generate.batches(rows, 128):
        histories = [({k: r[k] for k in ('fen', 'record') if k in r}, r['moves'],
                      list(range(1, len(r['moves']) + 1))) for r in batch]
        yield from zip(batch, native.encode_trajectories(histories), strict=True)


def path_conflicts(rows, blocked, formal):
    """Check all played prefixes against historical roots and formal identities."""
    from tools.learning import generate
    conflicts, formal_matches = {}, set()
    for row, positions in path_inputs(rows):
        for ply, inputs in enumerate(positions, 1):
            key = generate.input_key(inputs).hex()
            if key in blocked:
                conflicts.setdefault(row['family'], dict(ply=ply, key=key, id=row['id']))
            if key in formal:
                formal_matches.add(row['family'])
    return conflicts, formal_matches


def repair_banks(store, previous, prior, original, formal, cfg, candidates, exposed, eligible):
    from collections import Counter
    old = objects.fetch(store, cfg['repair'])
    banks = {role: objects.fetch(store, ref) for role, ref in old['banks'].items()}
    blocked = set(objects.fetch(previous, prior['protected_roots'])) | formal
    blocked.update(r[k] for r in original['starts'] for k in ('root', 'prefix'))
    # A transposition in any member exposes its linked family, even when the
    # seeded representative reached that family through a different move order.
    conflicts, formal_matches = path_conflicts(candidates, blocked, formal)
    changes = {role: [dict(index=i, id=row['id'], family=row['family'], source=row['source'],
                           conflict=conflicts[row['family']])
                      for i, row in enumerate(rows) if row['family'] in conflicts]
               for role, rows in banks.items()}
    for rows in banks.values():
        exposed.update(r[k] for r in rows for k in ('root', 'prefix', 'family'))
    counts = {role: max(Counter(r['source'] for r in replace).values(), default=0)
              for role, replace in changes.items()}
    fresh = families.reserve(candidates, exposed | conflicts.keys(), counts, ('human', 'legal'),
                             lambda r: objects.rank(SEED, r['id']), eligible)
    for role, replace in changes.items():
        pools = {s: iter([r for r in fresh[role] if r['source'] == s]) for s in ('human', 'legal')}
        for row in replace:
            banks[role][row['index']] = next(pools[row['source']])
    all_rows = [r for bank in banks.values() for r in bank]
    if len({r['family'] for r in all_rows}) != len(all_rows):
        raise ValueError('repaired banks share a family')
    for role, rows in banks.items():
        if [r['source'] for r in rows] != ['human', 'legal'] * QUOTAS[role]:
            raise ValueError(f'{role} lost its source allocation')
    bad, formal_bad = path_conflicts(all_rows, blocked, formal)
    if bad or formal_bad or {r['family'] for r in all_rows} & formal:
        raise ValueError('repaired reservation overlaps a historical or formal family')
    refs = {role: objects.save(store, f'banks/repaired/{role}.json.gz', rows)
            for role, rows in banks.items()}
    key = 'banks/repaired/selfplay.jsonl'
    raw = b''.join(encode(dict(moves=r['moves'])) for r in banks['selfplay'])
    assets.put(store, key, raw)
    return objects.save(store, 'reservation-v2.json', dict(old, banks=refs, repaired_from=cfg['repair'],
                        openings=dict(key=key, sha256=digest(raw)), changes=changes,
                        historical_path_keys=len(blocked), formal_path_keys=len(formal),
                        old_formal_conflicts={role: sum(r['family'] in formal_matches for r in rows)
                                              for role, rows in changes.items()},
                        checked_prefixes=sum(len(r['moves']) for r in all_rows)))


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


def protected_inputs(store, repaired=None):
    """Packed mover-relative inputs for every reserved formal and stage start."""
    import numpy as np
    import mshogi_learning as native
    from tools.learning import generate, shards
    previous = GCSStore(msh556_leaves.STORE)
    rows = objects.get(previous, 'formal/catalog.json.gz')['qualification']
    reservation = objects.get(store, 'reservation.json')
    reservations = [reservation] + ([objects.fetch(store, repaired)] if repaired else [])
    for catalog in reservations:
        for role, ref in catalog['banks'].items():
            if role != 'selfplay':
                rows.extend(objects.fetch(store, ref))
    roots = ({'moves': r['moves'][:end], **({'fen': r['fen']} if 'fen' in r else {})}
             for r in rows for end in (families.PREFIX_PLIES, len(r['moves'])))
    data = bytearray()
    for chunk in generate.batches(roots, 256):
        for inputs in native.encode_roots(chunk):
            row = dict(inputs=inputs, side='white', result_to_move=0.5, teacher_cp=0, ply=0)
            data.extend(pack_classical(row, 0, 0))
    return np.unique(shards.keys(np.frombuffer(data, shards.CHESS)))


def historical_held_inputs():
    """Only historical input identities and split masks; no sealed labels."""
    previous = GCSStore(msh556_leaves.STORE)
    bootstrap = GCSStore(msh555.STORE)
    prior = objects.get(previous, 'reservation.json')
    roles = prior['historical']
    raw = bootstrap.get(roles['key'])
    if digest(raw) != roles['sha256']:
        raise ValueError('classical input alias digest mismatch')
    aliases = gzip.decompress(raw)
    if len(aliases) % 33:
        raise ValueError('invalid historical input role table')
    # The archived mask bits are train=1, monitor=2, protected=4, sealed=8.
    held = {aliases[i:i + 32] for i in range(0, len(aliases), 33) if aliases[i + 32] & 14}
    successors = dict(key='pv-ranking-v1/verified/prior-successors.json',
                      sha256='aedf24488ef36992f789df6724526531684d4e383accfb28481170e5b8cb29d0')
    held.update(map(bytes.fromhex, objects.fetch(bootstrap, successors)['inputs']))
    for name in ('protected', 'protected_roots'):
        held.update(map(bytes.fromhex, objects.fetch(previous, prior[name])))
    for size in (4096, 8192):
        corpus = objects.get(previous, f'study/{size}/corpus.json')
        held.update(map(bytes.fromhex, objects.fetch(previous, corpus['monitor_keys'])))
    return held


def historical_matches(records, held):
    """Match packed boards to the original sorted-perspective JSON SHA-256."""
    from hashlib import sha256
    import numpy as np
    from tools.learning import chess_template, shards
    numbers = [str(n).encode('ascii') for n in range(chess_template.INPUTS)]
    found = np.zeros(len(records), dtype=bool)
    for start in range(0, len(records), 4096):
        part = records[start:start + 4096]
        inputs, _ = shards.chess_inputs(part, chess_template.PIECE_SQUARE, 1)
        halves = np.sort(inputs, axis=2).tolist()
        counts = np.bitwise_count(part['occupancy']).tolist()
        for i, ((own, other), n) in enumerate(zip(halves, counts, strict=True)):
            own = b','.join(map(numbers.__getitem__, own[:n]))
            other = b','.join(map(numbers.__getitem__, other[:n]))
            identity = sha256(b'[[' + own + b'],[' + other + b']]\n').digest()
            found[start + i] = identity in held
    return found


def prior_audit(store, cfg, work, index):
    """Check prior held identities against previously registered training corpora."""
    from tools.learning import fit, shards
    import numpy as np
    operations.single(cfg)
    held = historical_held_inputs()
    report = {}
    for name, ref in cfg['datasets'].items():
        dataset = objects.fetch(store, ref)
        if 'splits' in dataset:
            parts = [dataset['splits']['train']]
            remaining = parts[0]['positions']
            original = True
        else:
            parts, remaining = dataset['shards'], dataset['prefix']
            original = False
        rows = []
        examined = 0
        for part in parts:
            raw = store.get(part['key'])
            if digest(raw) != part['sha256']:
                raise ValueError('input shard differs from its fitted manifest')
            path = work / 'part.bin'
            path.write_bytes(raw)
            _, records = shards.read(path)
            portion = records[:remaining]
            matches = np.flatnonzero(historical_matches(portion, held))
            for i in matches:
                row = portion[i]
                valid = not original and fit.held_out(row['line'].reshape(1), 64)[0]
                rows.append(dict(index=examined + int(i), game=int(row['game']), ply=int(row['ply']),
                                 line=int(row['line']), part='validation' if valid else 'train'))
            examined += len(portion)
            remaining -= len(portion)
        if remaining:
            raise ValueError('missing rows from registered corpus')
        report[name] = dict(examined=examined, matches=rows)
    return objects.save(store, 'datasets/stage1-prior-input-audit.json',
                        dict(held_inputs=len(held), datasets=report))


def prefix_work(header, records, unit, remaining):
    """Count work through the last game of a position or whole-game node prefix."""
    import numpy as np
    first, end = header['games']
    nodes, searches = (header['counts'].get(k, 0) for k in ('nodes', 'searches'))
    available = len(records) if unit == 'positions' else nodes
    if remaining > available or remaining == available and (
            unit == 'nodes' or len(records) and records[-1]['game'] == end - 1):
        return len(records), nodes, searches, end, remaining == available
    per_game = np.asarray(header['game_work'], dtype=np.int64)
    if per_game.shape != (end - first, 2) or tuple(per_game.sum(axis=0)) != (nodes, searches):
        raise ValueError('per-game node/search counts differ from the shard totals')
    if unit == 'positions':
        take = remaining
        end = int(records[take - 1]['game']) + 1
    else:
        costs = per_game[:, 0].cumsum()
        end = first + int(np.searchsorted(costs, remaining, side='right'))
        take = int(np.searchsorted(records['game'], end))
    nodes, searches = map(int, per_game[:end - first].sum(axis=0))
    return take, nodes, searches, end, True


def dataset_audit(store, cfg, work, index):
    """Measure a prefix and remove exact transpositions to reserved inputs."""
    import numpy as np
    from tools.learning import shards
    operations.single(cfg)
    protected = protected_inputs(store, cfg.get('reservation'))
    historical = historical_held_inputs()
    extra = np.empty(0, dtype='V32')
    stage3 = np.empty(0, dtype='V32')
    previous = objects.fetch(store, cfg['nested_prefix']) if 'nested_prefix' in cfg else None
    if 'additional_protection' in cfg:
        protection = objects.fetch(store, cfg['additional_protection'])
        def packed(ref):
            raw = store.get(ref['key'])
            if digest(raw) != ref['sha256']:
                raise ValueError('additional protected input digest mismatch')
            return np.frombuffer(raw, dtype='V32')
        extra, stage3 = (packed(protection[name]) for name in ('all_paths', 'stage3_paths'))
    retrospective = {}
    prior_path_hits = added_path_removed = stage3_prior_hits = 0
    historical_removed = current_removed = 0
    used, parts, headers, refs = 0, [], [], []
    unit = 'nodes' if 'nodes' in cfg else 'positions'
    if cfg[unit] <= 0 or ('nodes' in cfg and 'positions' in cfg):
        raise ValueError('select a positive position count or node budget')
    measure_work = unit == 'nodes' or cfg.get('measure_work', False)
    total_before = nodes = searches = 0
    complete = False
    for key in cfg['shards']:
        path = work / 'part.bin'
        raw = store.get(key)
        path.write_bytes(raw)
        header, records = shards.read(path)
        keys = shards.keys(records)
        current = np.isin(keys, protected)
        earlier = historical_matches(records, historical)
        historical_removed += int(earlier.sum())
        current_removed += int(current.sum())
        overlap = current | earlier
        extra_removed = 0
        if len(extra):
            matches = np.isin(keys, extra) & ~overlap
            # Preserve the frozen carry. Count retrospective hits separately
            # and apply the expanded all-ply exclusions to every added row.
            prior_count = max(0, previous['prefix'] - used)
            remaining = np.flatnonzero(~overlap)
            boundary = (int(remaining[prior_count - 1]) + 1
                        if 0 < prior_count <= len(remaining) else len(records) if prior_count else 0)
            prior_path_hits += int(matches[:boundary].sum())
            for i in np.flatnonzero(matches[:boundary]):
                identity = keys[i].tobytes().hex()
                retrospective.setdefault(identity, []).append(dict(
                    index=used + int(np.searchsorted(remaining, i)), line=int(records['line'][i]),
                    game=int(records['game'][i]), ply=int(records['ply'][i])))
            if matches[:boundary].any():
                stage3_prior_hits += int(np.isin(keys[:boundary][matches[:boundary]], stage3).sum())
            matches[:boundary] = False
            extra_removed = int(matches.sum())
            added_path_removed += extra_removed
            overlap |= matches
        if overlap.any():
            records = records[~overlap]
            header = dict(header, positions=len(records), counts=dict(header['counts']))
            header['counts']['reserved_inputs_removed'] = int(overlap.sum())
            meta = encode(header)
            raw = struct.pack('<8sII', shards.MAGIC, shards.VERSION, len(meta)) + meta + records.tobytes()
            subdir = 'stage4-filtered' if extra_removed else 'reservation-filtered-v2'
            key = key.replace('datasets/', f'datasets/{subdir}/', 1)
            assets.put(store, key, raw)
        refs.append(dict(key=key, sha256=digest(raw)))
        total_before += len(overlap)
        headers.append(header)
        if measure_work:
            remaining = cfg[unit] - (used if unit == 'positions' else nodes)
            cut = prefix_work(header, records, unit, remaining)
            take, more_nodes, more_searches, end_game, complete = cut
            nodes += more_nodes
            searches += more_searches
        else:
            take = min(len(records), cfg['positions'] - used)
            complete = used + take == cfg['positions']
        parts.append(records[:take])
        used += take
        if complete:
            break
    if not complete or not used:
        raise ValueError(f'not enough generated games for {cfg[unit]} {unit}: {used} rows, {nodes} nodes')
    records = np.concatenate(parts)
    del parts
    result = dict(statistics=shards.statistics(records, headers), protected_keys=len(protected),
                  source_rows=total_before, shards=refs,
                  prefix=used, source_shards=cfg['shards'][:len(refs)],
                  historical_held_inputs=len(historical), historical_inputs_removed=historical_removed,
                  current_inputs_removed=current_removed, prefix_sha256=digest(records))
    if previous:
        n = previous['prefix']
        if (n >= used or refs[:len(previous['shards']) - 1] != previous['shards'][:-1]
                or cfg['shards'][:len(previous['source_shards'])] != previous['source_shards']
                or digest(records[:n]) != previous['prefix_sha256']):
            raise ValueError('the larger corpus does not reproduce the smaller eligible prefix')
        result['nested_prefix'] = dict(manifest=cfg['nested_prefix'], positions=n,
                                       sha256=previous['prefix_sha256'], added=used - n)
    if len(extra):
        if stage3_prior_hits:
            raise ValueError('the 64M carry contains a Stage 3 development path')
        membership = objects.fetch(store, protection['membership'])
        keys = set(retrospective)
        affected = {family: sorted(keys.intersection(path)) for family, path in membership['paths'].items()
                    if not keys.isdisjoint(path)}
        role_rows = {name: [dict(row, index=i, keys=affected[row['family']]) for i, row in enumerate(rows)
                            if row['family'] in affected] for name, rows in membership['roles'].items()}
        prior_matches = objects.save(store, 'datasets/stage4-retrospective-paths.json.gz', dict(
            prefix=previous['prefix'], rows=retrospective, roles_affected=role_rows,
            membership=protection['membership']))
        result['additional_protection'] = dict(manifest=cfg['additional_protection'],
            prior_prefix_path_matches=prior_path_hits, prior_stage3_path_matches=stage3_prior_hits,
            retrospective=prior_matches,
            additional_rows_removed=added_path_removed)
    if measure_work:
        result['work'] = dict(nodes=nodes, searches=searches, end_game=end_game,
                              budget_unit=unit, budget=cfg[unit], retained_per_search=used / searches)
    return objects.save(store, f"datasets/{cfg['name']}/audit-{used}.json", result)


def noise(store, cfg, work, index):
    """Compare fixed plies from the first 64 games to deeper same-evaluator search."""
    import numpy as np
    from tools.learning import shards
    operations.single(cfg)
    source = objects.fetch(store, cfg['generation'])
    first = source['first_game']
    end = first + 64
    paths = work / 'histories.jsonl'
    replay, _ = stack.play_shard(store, source, work, first, end, paths)
    _, sample = shards.read(replay)
    path = work / 'source.bin'
    path.write_bytes(store.get(cfg['shard']))
    _, original = shards.read(path)
    if not np.array_equal(sample, original[(original['game'] >= first) & (original['game'] < end)]):
        raise ValueError('replayed sample differs from generated labels')
    catalog = [json.loads(row) for row in store.get(source['openings']['key']).splitlines()]
    history = {r['game']: r['moves'] for r in map(json.loads, paths.read_text().splitlines())}
    selected, requests = [], []
    for game in sorted(set(sample['game'].tolist())):
        records = sample[sample['game'] == game]
        for row in sorted(records, key=lambda r: objects.rank(SEED, game, int(r['ply'])))[:2]:
            ply, line = int(row['ply']), int(row['line'])
            root = catalog[line]
            opening_moves = root.get('moves', [])
            n = len(opening_moves)
            if history[game][:n] != opening_moves:
                raise ValueError('replayed history differs from the opening')
            requests.append((dict(root, moves=history[game][:n + ply]), 24, 131072))
            selected.append(row)
    result = measure_noise(selected, requests, source['model'])
    return objects.save(store, f"datasets/{source['dataset']}/label-noise.json", result)


def measure_noise(selected, requests, model):
    import numpy as np
    import mshogi_learning as native
    if not requests:
        raise ValueError('no retained plies in the label-noise sample')
    judged = (native.judge_classical_roots(requests) if model is None else
              native.judge_roots(requests, (stack.MODELS / f'{model}.nnue').read_bytes(), model))
    paired = []
    for r, j in zip(selected, judged, strict=True):
        # Check the restored board in the same units as the source label.
        packed = pack_classical(dict(inputs=j['inputs'], side=('white', 'black')[r['side']],
                                     teacher_cp=int(r['score']), result_to_move=r['result'] / 2,
                                     ply=int(r['ply'])), int(r['line']), int(r['game']))
        if packed != r.tobytes():
            raise ValueError('deeper judgment used a different board')
        paired.append(dict(game=int(r['game']), ply=int(r['ply']), label_cp=int(r['score']),
                           deep_cp=j['score'], kind=j['kind'], mate=j['mate'], depth=j['depth']))
    differences = [r['label_cp'] - r['deep_cp'] for r in paired
                   if r['kind'] == 'move' and not r['mate'] and r['deep_cp'] is not None]
    result = dict(sample=paired, deep_nodes=requests[0][2], finite=len(differences),
                  mean_absolute_cp=float(np.mean(np.abs(differences))) if differences else None,
                  mean_signed_cp=float(np.mean(differences)) if differences else None)
    return result


def archived_noise(store, cfg, work, index):
    """Compare archived training labels against deeper classical searches on their original histories."""
    import numpy as np
    from tools.learning import chess_template, shards
    operations.single(cfg)
    dataset = objects.fetch(store, cfg['dataset'])
    ids = objects.fetch(store, dataset['identities'])['games']
    train = dataset['splits']['train']
    raw = store.get(train['key'])
    if digest(raw) != train['sha256']:
        raise ValueError('archived training shard checksum mismatch')
    path = work / 'train.bin'
    path.write_bytes(raw)
    _, records = shards.read(path)
    numbers = sorted(np.unique(records['game']).tolist(),
                     key=lambda n: objects.rank(SEED, *ids[n]))[:64]
    examples = records[np.isin(records['game'], numbers)]
    remote = assets.cloud('chess', chess_template.PROFILE)
    selected, requests, original_work = [], [], []
    for identity in dataset['lineage']:
        names = {ids[n][1]: n for n in numbers if ids[n][0] == identity}
        if not names:
            continue
        manifest = assets.checked_manifest(remote.get(f'{identity}/manifest.json'), identity)
        by_kind = {}
        for role, field in [('openings', 'id'), ('games', 'opening_id')]:
            found = {}
            for part in manifest['shards'][role]:
                data = remote.get(f"{identity}/{part['name']}")
                for row in assets.shard_rows(part, data):
                    if row[field] in names:
                        found[row[field]] = row
                if found.keys() == names.keys():
                    break
            by_kind[role] = found
        for name, number in names.items():
            opening, game = by_kind['openings'][name], by_kind['games'][name]
            work_by_ply = {ply: [depth, nodes] for ply, depth, nodes in game['teacher_work']}
            rows = examples[examples['game'] == number]
            for row in sorted(rows, key=lambda r: objects.rank(SEED, number, int(r['ply'])))[:2]:
                ply = int(row['ply'])
                root = {k: opening[k] for k in ('fen', 'record') if k in opening}
                root['moves'] = opening.get('moves', []) + game['moves'][:ply]
                requests.append((root, 24, 524288))
                selected.append(row)
                original_work.append(work_by_ply[ply])
    result = measure_noise(selected, requests, None)
    for row, (depth, nodes) in zip(result['sample'], original_work, strict=True):
        row.update(archived_depth=depth, archived_nodes=nodes)
    return objects.save(store, 'datasets/classical-original/label-noise.json', result)



def dataset_overlap(store, cfg, work, index):
    """Compare unique mover-relative inputs of the exact fitted prefixes."""
    import numpy as np
    from tools.learning import shards
    operations.single(cfg)
    keys = {}
    for name, ref in cfg['datasets'].items():
        manifest = objects.fetch(store, ref)
        if 'splits' in manifest:
            # The archival validation and test positions cannot enter a fit.
            parts = [manifest['splits']['train']]
            remaining = parts[0]['positions']
        else:
            parts, remaining = manifest['shards'], manifest['prefix']
        spans = []
        path = work / 'part.bin'
        for part in parts:
            raw = store.get(part['key'])
            if digest(raw) != part['sha256']:
                raise ValueError(f"{name} shard checksum mismatch")
            path.write_bytes(raw)
            _, records = shards.read(path)
            portion = records[:remaining]
            spans.append(shards.keys(portion))
            remaining -= len(portion)
        if remaining:
            raise ValueError(f'{name} has a missing shard')
        keys[name] = np.unique(np.concatenate(spans))
    counts = {}
    for i, a in enumerate(keys):
        for b in list(keys)[:i]:
            small, large = sorted((keys[a], keys[b]), key=len)
            shared = 0
            for start in range(0, len(small), 250000):
                chunk = small[start:start + 250000]
                where = np.searchsorted(large, chunk)
                valid = where < len(large)
                shared += int(np.count_nonzero(large[where[valid]] == chunk[valid]))
            counts[f'{a}/{b}'] = dict(shared=shared, fractions={a: shared / len(keys[a]),
                                                                 b: shared / len(keys[b])})
    return objects.save(store, f"datasets/overlap-{cfg['stage']}.json",
                        dict(datasets=cfg['datasets'], unique={n: len(v) for n, v in keys.items()},
                             intersections=counts))


def register_model(work, key, data, ancestry, selection, origin):
    from tools.learning import lifecycle
    import mshogi_learning as native
    remote = lifecycle.store()
    model, export = lifecycle.save_model(work, data, ancestry, selection, remote)
    record = dict(status='candidate', engine_revision=native.REVISION, parent_generation=msh555.F1,
                  candidate_generation=None, model=dict(sha256=model, export_id=export),
                  datasets=ancestry['datasets'], settings=origin, match=None)
    generation = lifecycle.save_generation(work, record, remote=remote)
    return dict(key=key, model=model, export=export, generation=generation)


def register_candidates(store, cfg, work, index):
    """Register each selected epoch and its corpus before the common screen."""
    operations.single(cfg)
    players = {}
    for name, run in cfg['fits'].items():
        settings = objects.fetch(store, run['settings'])
        report_key = f"fits/{settings['name']}/fit.json"
        report_raw = store.get(report_key)
        report = json.loads(report_raw)
        selected = report['selected']
        key = f"fits/{settings['name']}/{selected['model']}"
        dataset = objects.fetch(store, run['dataset'])
        if 'splits' in dataset:
            if (report['spec']['shards'] != [dataset['splits']['train']['sha256']]
                    or report['spec']['validation_shards'] != [dataset['splits']['validation']['sha256']]):
                raise ValueError(f'{name} has different classical splits')
        elif (report['spec']['shards'] != [part['sha256'] for part in dataset['shards']]
              or report['spec']['positions'] != dataset['prefix']):
            raise ValueError(f'{name} has a different training prefix')
        datasets = [run['dataset']['sha256']]
        ancestry = dict(datasets=datasets, config=dict(parent_generation=msh555.F1),
                        source=STORE, fit=run['settings'], corpus=run['dataset'],
                        report=dict(key=report_key, sha256=digest(report_raw)))
        selection = dict(epoch=selected['epoch'], criterion='minimum validation loss within the fit')
        data = store.get(key)
        if not selected['model'].endswith(f'-{digest(data)}.nnue'):
            raise ValueError(f'{name} export differs from the selected epoch')
        origin = dict(source=STORE, training=run['settings'], stage=cfg['stage'], shape=name,
                      initialize_from=settings['config'].get('initialize_from'))
        players[name] = register_model(work, key, data, ancestry, selection, origin)
    return objects.save(store, f"candidates/{cfg['stage']}.json", players)


def reuse_pairs(store, cfg, work, index):
    """Reuse only identical, already verified games on unchanged opening rows."""
    from concurrent.futures import ThreadPoolExecutor
    from tools.experiments.core import decode
    from tools.learning.campaign import matches
    operations.single(cfg)
    evidence = GCSStore(EVIDENCE)
    results = {}
    for item in cfg['reuse']:
        before = objects.fetch(store, item['decision'])['settings']
        name, dest = item['candidate'], item['series']
        old_bank = objects.fetch(store, before['bank'])
        new_bank = objects.fetch(store, item['bank'])
        if len(old_bank) != len(new_bank) or before['series'] == dest:
            raise ValueError('reused series needs a corrected bank of the same size')
        source = before['series']
        rows = matches.read(store, evidence, before, name, 0, len(old_bank))
        admitted = [i for i in range(len(rows)) if new_bank[i] == old_bank[i]]

        def copy(i):
            old = matches.pair_key(source, name, i)
            new = matches.pair_key(dest, name, i)
            for swap in range(2):
                key = f'{old}/{swap}'
                raw = evidence.get(key + '/result.json')
                game = decode(raw)
                verified = matches.validated(evidence, key, game)
                if (game['family'] != new_bank[i]['family'] or game['opening'] != new_bank[i]['id']
                        or game['swapped'] != bool(swap) or verified['score'] != rows[i]['scores'][swap]):
                    raise ValueError('archived game and pair differ')
                if game['issues'] or game['flag_review']:
                    assets.put(evidence, f'{new}/{swap}/technical-review.json',
                               evidence.get(key + '/technical-review.json'))
                # Preserve the old report key. The match runner checks the exact
                # native request, including the binaries, model, opening and clock,
                # before accepting this cached game in the corrected series.
                assets.put(evidence, f'{new}/{swap}/result.json', raw)

        with ThreadPoolExecutor(12) as pool:
            list(pool.map(copy, admitted))
        results[dest] = dict(candidate=name, decision=item['decision'], bank=item['bank'],
                             accepted=len(admitted), replaced=sorted(set(range(len(rows))) - set(admitted)))
    return objects.save(store, cfg['result_key'], results)


def paired_prefix(left, right):
    """Compare only the families that both arms played before either stopped."""
    common = min(len(left), len(right))
    left, right = left[:common], right[:common]
    by_left, by_right = estimate.by_source(left), estimate.by_source(right)
    return dict(estimate.paired(left, right),
                sources={name: estimate.paired(rows, by_right[name])
                         for name, rows in by_left.items()})


def gate_evidence(rounds, carry, comparisons, volume=None):
    """Doc-2 section 10 evidence. A subsequent tranche still requires John's decision."""
    last = rounds[-1]
    if not last['finished']:
        raise ValueError('the stage 2 screen is still in progress')
    tables = {}
    for state in rounds:
        tables.update(state['tables'])
    # Exclude the carried 1M model from the absolute stage-2 test. The last
    # round always includes the strongest remaining newly fitted candidate.
    names = [name for name in last['settings']['candidates']
             if name != carry and name in last['common_scores']]
    best = max(names, key=last['common_scores'].__getitem__)
    score = estimate.stratified(tables[best], balanced=False)
    gain = paired_prefix(tables[best], tables[carry])
    absolute = score['score'] - 0.5 > 2 * score['se']
    improved = gain['mean'] > gain['se']
    contrasts = {}
    if volume is not None:
        tables['volume-1M'] = volume
    for label, (left, right) in comparisons.items():
        contrasts[label] = dict(left=left, right=right, **paired_prefix(tables[left], tables[right]))
    return dict(screen_leader=last['leader'], best_stage2=best, carry=carry,
                score_against_f1=score, gain_against_carry=gain,
                above_f1_by_two_se=absolute, gain_above_one_se=improved,
                meets_stage3_condition=absolute or improved, contrasts=contrasts)


def gate_one(store, cfg, work, index):
    operations.single(cfg)
    last = objects.fetch(store, cfg['final_round'])
    rounds = [objects.get(store, screen.key(last['settings'], i)) for i in range(last['round'])]
    volume = None
    if cfg.get('volume_diagnostic'):
        diagnostic = objects.fetch(store, cfg['volume_diagnostic'])
        for key in ('bank', 'clock', 'slots', 'image', 'opponent'):
            if diagnostic['settings'][key] != last['settings'][key]:
                raise ValueError(f'volume comparison differs in {key}')
        (name,) = diagnostic['settings']['candidates']
        volume = diagnostic['tables'][name]
        if len(volume) != 64:
            raise ValueError('the volume attribution needs its declared 64 families')
    report = gate_evidence([*rounds, last], cfg['carry'], cfg['comparisons'], volume)
    return objects.save(store, 'gates/stage2.json', dict(report, settings=cfg))


OPERATIONS = dict(stack.OPERATIONS, **operations.standard(sys.modules[__name__]),
                  reserve=reserve, convert=convert, dataset_audit=dataset_audit, noise=noise,
                  register_candidates=register_candidates, dataset_overlap=dataset_overlap,
                  archived_noise=archived_noise, prior_audit=prior_audit, reuse_pairs=reuse_pairs, gate_one=gate_one)


if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
