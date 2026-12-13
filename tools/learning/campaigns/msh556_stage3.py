"""MSH-55.6, the approved fixed-architecture Chess scaling comparison."""

from collections import defaultdict
import gzip
import math
import sys

from tools.experiments.core import digest
from tools.experiments.gcp import GCSStore
from tools.learning import generate
from tools.learning.campaign import estimate, families, jobs, objects, operations
from tools.strength.stats import elo_from_score
from . import msh555, msh556, msh556_leaves, msh556_stages as stages

STORE = stages.STORE
EVIDENCE = stages.EVIDENCE
APPROVAL = 'Chess stage 3, 64M eligible positions, US$15, approved by John on 2026-12-12 at d22c5e1'
DECISIONS = [
    dict(kind='screen', key='screen/msh556-s3-screen/round-0.json',
         sha256='63f5c6352c7ff60de55a0468f6cf1769a0fc332c0a81e94e12eb43544917e505'),
    dict(kind='screen', key='screen/msh556-s3-screen/round-1.json',
         sha256='dc12079dd32c738d0a6e92eb325473d06921f288cf94236a481bc59705932e7d'),
]


def earlier_study_keys(previous):
    """Identities of the actual historical study inputs, including branch tips."""
    seen = set()
    for size in (4096, 8192):
        corpus = objects.get(previous, f'study/{size}/corpus.json')
        for ref in [*corpus['anchors'], *(v for k, v in corpus['data'].items() if k != 'monitor')]:
            if ref['sha256'] in seen:
                continue
            seen.add(ref['sha256'])
            for row in objects.fetch(previous, ref):
                yield generate.input_key(row['inputs']).hex()
                for branch in row.get('branches', []):
                    yield generate.input_key(branch['child']).hex()
                    yield generate.input_key(branch['tip']).hex()


def training_path_matches(store, datasets, packed, work, watch=()):
    """Find candidate path inputs in the registered corpora without loading them together."""
    import numpy as np
    from tools.learning import shards
    ordered = np.frombuffer(b''.join(sorted(packed)), dtype='V32')
    hits, counts = set(), {}
    for name, ref in datasets.items():
        corpus = objects.fetch(store, ref)
        remaining = corpus['prefix']
        hit_indices = set()
        for part in corpus['shards']:
            raw = store.get(part['key'])
            if digest(raw) != part['sha256']:
                raise ValueError(f'{name} training shard checksum mismatch')
            path = work / 'part.bin'
            path.write_bytes(raw)
            _, records = shards.read(path)
            portion = records[:remaining]
            keys = shards.keys(portion)
            indices = np.searchsorted(ordered, keys)
            valid = indices < len(ordered)
            in_range = indices[valid]
            hit_indices.update(np.unique(in_range[ordered[in_range] == keys[valid]]).tolist())
            remaining -= len(portion)
            if not remaining:
                break
        if remaining:
            raise ValueError(f'{name} has a missing shard')
        counts[name] = dict(prefix=corpus['prefix'], path_inputs_matched=len(hit_indices))
        matched = {ordered[i].tobytes() for i in hit_indices}
        if watch:
            counts[name]['watched_hits'] = sorted(k.hex() for k in matched.intersection(watch))
        hits.update(matched)
    return hits, counts


def opening_history(store, additional_banks=(), *, archived=(), reopen=None, formal_alias_keys=(), pool=(),
                    include_superseded=False):
    """Link the complete historical opening catalogs and candidate pool."""
    previous, prior, original, formal, formal_keys, candidates, blocked = stages.opening_pool()
    blocked.update(key.hex() for key in stages.historical_held_inputs())
    bootstrap = GCSStore(msh555.STORE)
    if include_superseded:
        blind = objects.get(bootstrap, 'pv-ranking-v1/reservation.json')
        raw = bootstrap.get(blind['aliases']['key'])
        if digest(raw) != blind['aliases']['sha256']:
            raise ValueError('incorrect superseded PV identity table')
        aliases = gzip.decompress(raw)
        if len(aliases) % 33:
            raise ValueError('incomplete superseded PV identity table')
        blocked.update(aliases[i:i+32].hex() for i in range(0,len(aliases),33))
    # Historical aggregate protection includes formal self-reservations.
    # The formal reserve audit supplies their typed independent observations below.
    blocked.difference_update(formal_alias_keys)
    blocked.update(earlier_study_keys(previous))
    prior_rows = list(archived)
    held_roles = {}
    if pool:
        families.annotate(pool)
        candidates.extend(pool)

    def add(name, rows, held=True):
        # Exempt only the exact reservation aliases currently under re-audit.
        # The same family in another historical role remains protected.
        if reopen and name in reopen:
            aliases = reopen[name]
            rows = [r for r in rows if aliases.get(r['id']) !=
                    {k: r[k] for k in ('moves', 'fen', 'record') if k in r}]
        prior_rows.extend(rows)
        if held:
            held_roles[name] = rows

    add('formal', formal)
    for name in ('starts', 'qualification', 'development', 'exposed', 'performance'):
        add('bootstrap/' + name, original[name], held=name != 'starts')
    if include_superseded:
        name = 'convergence-v1/fresh-openings.json.gz'
        add(name + '/development', objects.get(bootstrap, name)['development'])
        add('pv-ranking-v1/superseded-panel', objects.fetch(bootstrap, blind['panel']))
    for name in ('convergence-v1/fresh-openings-v2.json.gz', 'pv-ranking-v1/verified/bank-b.json.gz'):
        add(name + '/development', objects.get(bootstrap, name)['development'])
    add('convergence-v1/move-panel', objects.get(bootstrap, 'convergence-v1/move-panel.json'))
    diagnostic = objects.get(bootstrap, 'pv-ranking-v1/verified/reservation.json')['panel']
    add('pv-ranking-v1/panel', objects.fetch(bootstrap, diagnostic))
    first = GCSStore(msh556.STORE)
    earlier = objects.fetch(first, prior['previous'])
    cohort = objects.fetch(first, earlier['cohort'])
    add('first/cohort', cohort, held=False)
    held_roles['first/cohort-validation'] = [r for r in cohort if r['role'] == 'validation']
    for name, ref in earlier['banks'].items():
        add('first/' + name, objects.fetch(first, ref))
    for name in msh556_leaves.EXPOSURE:
        if name.startswith('banks/'):
            add('leaves/' + name, objects.get(previous, name),
                held=name not in ('banks/fresh.json.gz', 'banks/retained.json.gz'))
    for reservation in ('reservation.json', 'reservation-v2.json'):
        for name, ref in objects.get(store, reservation)['banks'].items():
            add(reservation + '/' + name, objects.fetch(store, ref), held=name != 'selfplay')
    for ref in additional_banks:
        add(ref['key'], objects.fetch(store, ref))
    # Preserve stored identities as well as the current linked family. A new
    # root must also avoid transpositions at intermediate plies of an old line.
    blocked.update(row[k] for row in prior_rows for k in ('family', 'root', 'prefix') if row.get(k))
    families.annotate(prior_rows)
    families.link(prior_rows, candidates)
    blocked.update(row[k] for row in prior_rows for k in ('family', 'root', 'prefix'))
    blocked.update(formal_keys - set(formal_alias_keys))
    # Include every pool member linked to an earlier bank, not only the
    # chosen row. A transposition through a sibling also exposes that family.
    if additional_banks:
        prior_families = {r['family'] for r in prior_rows}
        siblings = [r for r in candidates if r['family'] in prior_families]
        prior_rows.extend(siblings)
        blocked.update(r[k] for r in siblings for k in ('family', 'root', 'prefix'))
    return prior_rows, candidates, blocked, held_roles


def reserve(store, cfg, work, index):
    """Check all candidate plies against protected identities and the fitted prefixes."""
    import numpy as np
    from tools.learning import shards
    operations.single(cfg)
    name = cfg.get('bank_name', 'stage3')
    per_source = cfg.get('families_per_source', 128)
    prior_rows, candidates, blocked, held_roles = opening_history(store, cfg.get('prior_banks', []))
    prior_paths = {generate.input_key(inputs).hex()
                   for _, positions in stages.path_inputs(prior_rows) for inputs in positions}
    exposed = blocked | prior_paths
    excluded = {r['family'] for r in candidates if {r['root'], r['prefix'], r['family']} & exposed}
    remaining = [r for r in candidates if r['family'] not in excluded]
    # Check every member, before deriving a single representative per family.
    paths, roots, packed = defaultdict(set), defaultdict(set), {}
    for row, positions in stages.path_inputs(remaining):
        family = row['family']
        keys = [generate.input_key(inputs).hex() for inputs in positions]
        paths[family].update(keys)
        roots[family].update((row['root'], row['prefix'], family))
        if not blocked.isdisjoint(keys):
            excluded.add(family)
            continue
        for key, inputs in zip(keys, positions, strict=True):
            if key not in packed:
                record = stages.pack_classical(dict(inputs=inputs, side='white', result_to_move=0.5,
                                                    teacher_cp=0, ply=0), 0, 0)
                packed[key] = shards.keys(np.frombuffer(record, shards.CHESS))[0].tobytes()
    hits, counts = training_path_matches(store, cfg['datasets'], set(packed.values()), work)
    training_keys = {key for key, value in packed.items() if value in hits}
    excluded.update(family for family, keys in paths.items() if not keys.isdisjoint(training_keys))
    used_paths, used_roots = set(), set()

    def eligible(role, row):
        family = row['family']
        if not (paths[family].isdisjoint(used_roots) and roots[family].isdisjoint(used_paths)):
            return False
        score = families.balance(row)
        if score is None:
            return False
        row['screen_score'] = score
        used_paths.update(paths[family])
        used_roots.update(roots[family])
        return True

    rows = families.reserve(candidates, excluded, {name: per_source}, ('human', 'legal'),
                            lambda r: objects.rank(stages.SEED, r['id']), eligible)[name]
    assert [r['source'] for r in rows] == ['human', 'legal'] * per_source
    if (len({r['family'] for r in rows}) != 2 * per_source or not used_roots.isdisjoint(exposed)
            or not used_paths.isdisjoint(blocked | training_keys)):
        raise ValueError(f'{name} opening identity overlap')
    bank = objects.save(store, f'banks/{name}.json.gz', rows)
    return objects.save(store, f'banks/{name}-audit.json', dict(
        bank=bank, datasets=cfg['datasets'], training_audits=counts, prior_path_keys=len(prior_paths),
        prior_identities=len(blocked), prior_stage_catalogs=['reservation.json', 'reservation-v2.json'],
        formal_catalog_entries=len(held_roles['formal']), historical_and_training_matches=0,
        selected_families=2 * per_source, human=per_source, legal=per_source, seed=stages.SEED,
        selected_plies=sum(len(r['moves']) for r in rows), selected_family_path_identities=len(used_paths),
        selected_family_roots_and_prefixes=len(used_roots)))


def gate_evidence(state):
    """Paired, equal-source scale gain, and each model's Elo against frozen F1."""
    if not state['finished']:
        raise ValueError('the stage 3 screen is still in progress')
    carry, scale = (state['tables'][name] for name in ('carry', 'scale'))
    result = paired_evidence(carry, scale)
    difference = result['difference_elo']
    result['meets_stage4_condition'] = (difference is not None and difference >= 15
                                        and result['gain']['interval'][0] > 0)
    return result


def paired_evidence(carry, scale):
    """Source-balanced estimates and covariance-aware Elo difference on shared families."""
    gain_rows, common_carry, common_scale = [], [], []
    for a, b in zip(carry, scale, strict=True):
        if (a['family'], a['opening'], a['i'], estimate.source(a)) != (
                b['family'], b['opening'], b['i'], estimate.source(b)):
            raise ValueError('the scale comparison requires aligned families')
        if a['pair_score'] is not None and b['pair_score'] is not None:
            gain_rows.append(dict(b, pair_score=b['pair_score'] - a['pair_score']))
            common_carry.append(a)
            common_scale.append(b)
    if len({r['family'] for r in carry}) != len(carry):
        raise ValueError('the scale comparison repeated a family')
    sources = ['human', 'legal']
    gain = estimate.stratified(gain_rows, sources, balanced=False)
    arms = {}
    for name, rows in [('carry', common_carry), ('scale', common_scale)]:
        score = estimate.stratified(rows, sources, balanced=False)
        limits = [elo_from_score(x) for x in score['interval']]
        point = elo_from_score(score['score'])
        arms[name] = dict(**score, elo=point if math.isfinite(point) else None,
                          elo_interval=[x if math.isfinite(x) else None for x in limits],
                          strength=estimate.strength(rows))
    by_source = {name: estimate.paired(left, estimate.by_source(common_carry)[name])
                 for name, left in estimate.by_source(common_scale).items()}
    delta_elo, interval = None, None
    if all(arm['elo'] is not None for arm in arms.values()):
        delta_elo = arms['scale']['elo'] - arms['carry']['elo']
        # Source-stratified delta method; keep the two observations on each
        # family together so that the uncertainty includes their covariance.
        slopes = {name: 400 / (math.log(10) * a['score'] * (1 - a['score'])) for name, a in arms.items()}
        contrasts = [dict(b, pair_score=slopes['scale'] * b['pair_score'] - slopes['carry'] * a['pair_score'])
                     for a, b in zip(common_carry, common_scale, strict=True)]
        half = estimate.Z95 * estimate.stratified(contrasts, sources, balanced=False)['se']
        interval = [delta_elo - half, delta_elo + half]
    return dict(pairs_per_arm=len(carry), common=len(gain_rows), sources=by_source, gain=gain,
                arms=arms, difference_elo=delta_elo, paired_elo_interval=interval)


def gate_two(store, cfg, work, index):
    operations.single(cfg)
    state = objects.fetch(store, cfg['final_round'])
    return objects.save(store, 'gates/stage3.json', dict(gate_evidence(state), settings=cfg))


OPERATIONS = {name: stages.OPERATIONS[name] for name in (
    'generate', 'dataset_audit', 'fit', 'register_candidates', 'screen', 'screen-result')}
OPERATIONS.update(reserve=reserve, gate_two=gate_two)


if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
