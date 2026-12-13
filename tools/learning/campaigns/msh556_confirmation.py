"""Independent, fixed-size Chess confirmation of the frozen 64M export."""
from collections import defaultdict
import sys

from tools.experiments.core import digest, encode
from tools.experiments.gcp import GCSStore
from tools.learning import assets, generate, stack
from tools.learning.campaign import clock, families, jobs, objects, operations
from . import msh555, msh556_stage3 as scale, msh556_stages as stages

STORE, EVIDENCE = stages.STORE, stages.EVIDENCE
APPROVAL = 'John approved 384 fresh 64M/F1 pairs at 60+0.6, US$6 incremental, on 2026-12-13'
CARRY = '0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49'
SERIES = 'msh556-confirm-64m'
AUDIT = 'banks/independent-confirmation-audit.json'
RULES = {SERIES: stages.RULES['confirmation']}
DECISIONS = [
    dict(kind='clock', key='clocks/msh556-confirm-64m.json', rule=SERIES,
         sha256='6523b6fa25d90afcf60a9ba52617333701d58b7ba53cbaa0e0f9079a00769c72'),
]


def position(row):
    return {k: row[k] for k in ('fen', 'record', 'moves') if k in row}


def archive_identities(dataset_ids, reopen_reserved=None):
    """Project historical records onto opening, split-input and supplier-trajectory identities."""
    import mshogi_learning as native
    remote = GCSStore(msh555.ROOT + '/datasets')
    openings, keys, counts = {}, set(), {}
    for identity in dataset_ids:
        manifest = assets.checked_manifest(remote.get(identity + '/manifest.json'), identity)

        def rows(kind):
            for shard in manifest['shards'][kind]:
                yield from assets.shard_rows(shard, remote.get(identity + '/' + shard['name']))

        def remember(row):
            # Two old catalogues may name the same line differently or attach different families.
            retained = dict(position(row), id=row['id'], family=row['family'])
            openings[digest(encode(retained))] = retained

        lines = {}
        for row in rows('openings'):
            remember(row)
            lines[row['id']] = position(row)
        reopened = 0
        for row in rows('reserved'):
            opening = row['opening']
            if reopen_reserved and reopen_reserved(identity, opening):
                reopened += 1
                continue
            remember(opening)
            keys.add(generate.input_key(row['input']).hex())
        for part in assets.PARTS:
            for row in rows(part):
                keys.add(generate.input_key(row['inputs']).hex())
        # Some supplier datasets store games and the selected plies instead of split rows.
        for batch in generate.batches(rows('games'), 128):
            histories = [(lines[g['opening_id']], g['moves'], g['selected_plies']) for g in batch]
            for g, sequence in zip(batch, native.encode_trajectories(histories), strict=True):
                keys.add(g['root_input_sha256'])
                keys.update(generate.input_key(v).hex() for v in sequence)
        counts[identity] = {k: sum(s['rows'] for s in v) for k, v in manifest['shards'].items()}
        if reopen_reserved:
            counts[identity]['own_reservation_aliases'] = reopened
    return list(openings.values()), keys, counts


def eligible_bank(fixed, candidates, paths, roots, excluded, spare_families, balance, role='confirmation'):
    """Keep passing slots. Fill objective failures in source and seeded family order."""
    used_paths, used_roots = set(), set()

    def acceptable(family):
        return (family not in excluded and family not in used_roots and
                paths[family].isdisjoint(used_roots) and roots[family].isdisjoint(used_paths))

    def keep(row):
        used_paths.update(paths[row['family']])
        used_roots.update(roots[row['family']])

    selected = list(fixed)
    bad = []
    for i, row in enumerate(fixed):
        if acceptable(row['family']):
            keep(row)
        else:
            bad.append(i)
    reserve = defaultdict(list)
    seen = {r['family'] for r in fixed} | spare_families
    for row in sorted(candidates, key=lambda r: objects.rank(stages.SEED, r['id'])):
        family = row['family']
        if family not in seen:
            seen.add(family)
            reserve[families.source(row)].append(row)
    pools = {source: iter(pool) for source, pool in reserve.items()}
    for i in bad:
        before = fixed[i]
        for row in pools.get(families.source(before), ()):
            if acceptable(row['family']):
                score = balance(row)
                if score is not None:
                    selected[i] = dict(row, role=role, source=families.source(before), screen_score=score)
                    keep(selected[i])
                    break
        else:
            raise ValueError(f'insufficient fresh {families.source(before)} families at {role} slot {i}')
    return selected, bad, used_paths, used_roots


def path_audit(store, cfg, work, prior, candidates, targets, blocked, *, targets_only=False, watched=()):
    """Check all linked members, in both directions, against old roles and fitted boards."""
    import numpy as np
    from tools.learning import shards
    # Target rows need exactly the same transitive linkage as the earlier catalogues.
    families.annotate(targets)
    families.link(prior, candidates + targets)
    prior_families = {r['family'] for r in prior}
    prior.extend(r for r in candidates if r['family'] in prior_families)
    prior_moves = {digest(encode(position(r))): r for r in prior}
    prior_paths = {generate.input_key(v).hex() for _, seq in stages.path_inputs(prior_moves.values()) for v in seq}
    blocked.update(row[k] for row in prior for k in ('root', 'prefix', 'family'))
    wanted = {r['family'] for r in targets}
    if not targets_only:
        wanted.update(r['family'] for r in candidates if not r.get('archival_sibling'))
    wanted.difference_update(prior_families)
    relevant = [row for row in candidates + targets if row['family'] in wanted]
    paths, roots, representations = defaultdict(set), defaultdict(set), {}
    for row, seq in stages.path_inputs(relevant):
        family = row['family']
        roots[family].update((row['root'], row['prefix'], family))
        for inputs in seq:
            key = generate.input_key(inputs).hex()
            paths[family].add(key)
            if key not in representations:
                record = stages.pack_classical(dict(inputs=inputs, side='white', result_to_move=0.5,
                                                     teacher_cp=0, ply=0), 0, 0)
                representations[key] = shards.keys(np.frombuffer(record, shards.CHESS))[0].tobytes()
    fitted, branch_counts = scale.training_path_matches(
        store, cfg['datasets'], set(representations.values()).union(watched), work, watch=watched)
    occupied = blocked | {k for k, packed in representations.items() if packed in fitted}
    protected_roots = occupied | prior_paths
    excluded = set(prior_families)
    for f, path in paths.items():
        if not path.isdisjoint(occupied) or not roots[f].isdisjoint(protected_roots):
            excluded.add(f)
    return paths, roots, excluded, occupied, protected_roots, branch_counts, len(prior_paths)


def audit(store, cfg, work, index):
    operations.single(cfg)
    previous = objects.get(store, 'reservation-v2.json')['banks']
    original = {role: objects.fetch(store, previous[role]) for role in ('confirmation', 'spares')}
    reopen = {catalog + '/' + role: {r['id']: position(r) for r in rows}
              for role, rows in original.items() for catalog in ('reservation.json', 'reservation-v2.json')}
    expected = objects.get(store, 'jobs/msh556-s4-bank/settings.json')['datasets']
    if (cfg['datasets'] != expected or
            digest(encode(sorted(cfg['archived_datasets']))) != '01ed6f592d8925b17f7248752f0b9872e487514799e8d6d89d33efe32f44981b'):
        raise ValueError('incomplete historical training inputs')
    archived, archive_keys, archive_counts = archive_identities(cfg['archived_datasets'])
    for k in store.list('clocks/'):
        if k.endswith('-spares.json.gz'):
            archived.extend(objects.get(store, k))
    banks = [objects.get(store, f'banks/stage{n}-audit.json')['bank'] for n in (3, 4)]
    prior, candidates, blocked, roles = scale.opening_history(store, banks, archived=archived, reopen=reopen)
    blocked.update(archive_keys)
    if len(roles['formal']) != 3200:
        raise ValueError('incomplete formal catalog')
    targets = original['confirmation'] + original['spares']
    paths, roots, excluded, occupied, protected_roots, branch_counts, prior_plies = path_audit(
        store, cfg, work, prior, candidates, targets, blocked)
    prior_families = {r['family'] for r in prior}
    fixed, spares = original['confirmation'], original['spares']
    final, bad, used_paths, used_roots = eligible_bank(fixed, candidates, paths, roots, excluded,
        {r['family'] for r in spares}, families.balance)
    clean_spares = []
    for row in spares:
        f = row['family']
        if f not in excluded and f not in used_roots and paths[f].isdisjoint(used_roots) and roots[f].isdisjoint(used_paths):
            used_paths.update(paths[f])
            used_roots.update(roots[f])
            clean_spares.append(row)
    if ([families.source(r) for r in final] != ['human', 'legal'] * 192 or
            len({r['family'] for r in final}) != 384 or not used_paths.isdisjoint(occupied) or
            not used_roots.isdisjoint(protected_roots)):
        raise ValueError('confirmation opening audit failed')
    changes = [dict(index=i, source=families.source(fixed[i]), old=fixed[i]['id'], new=final[i]['id']) for i in bad]
    bank = objects.save(store, 'banks/independent-confirmation.json.gz', final)
    spare_ref = objects.save(store, 'banks/independent-confirmation-spares.json.gz', clean_spares)
    checks = {f: dict(previous_family=f in prior_families, path_hits=len(paths[f] & occupied),
                      reverse_hits=len(roots[f] & protected_roots)) for f in {r['family'] for r in targets}}
    return objects.save(store, AUDIT, dict(slot_checks=[checks[r['family']] for r in fixed],
        spare_checks=[checks[r['family']] for r in spares], bank=bank, spares=spare_ref, original=previous['confirmation'],
        changes=changes, settings=cfg, human=192, legal=192, archive=archive_counts,
        archived_inputs=len(archive_keys), branches=branch_counts, protected_roles={k: len(v) for k,v in roles.items()},
        previous_all_plies=prior_plies, previous_root_inputs=len(blocked), zero_conflicts=True,
        spares_by_source={s: sum(families.source(r) == s for r in clean_spares) for s in ('human','legal')}))


def verify_protocol(store, cfg):
    result = objects.get(store, AUDIT)
    candidate = objects.get(store, 'candidates/stage4.json')['carry']
    if (not result['zero_conflicts'] or (result['human'], result['legal']) != (192, 192)
            or candidate['model'] != CARRY or cfg['players'] != dict(carry=candidate, F1=dict(model=stack.F1))
            or cfg['bank'] != result['bank'] or cfg['spares'] != result['spares']
            or cfg['series'] != SERIES or cfg['stage'] != SERIES or cfg['slots'] != 2
            or cfg['clock'] != '60+0.6' or cfg.get('nodes') or cfg['opponent'] != 'F1'
            or cfg['candidates'] != ['carry'] or cfg['sources'] != ['human', 'legal']):
        raise ValueError('confirmation requires the audited bank and frozen equal-time players')


def play(store, cfg, work, index):
    verify_protocol(store, cfg)
    if cfg['tasks'] != 8 or (cfg['first'], cfg['end']) not in ((0, 192), (192, 384), (0, 384)):
        raise ValueError('unexpected confirmation allocation')
    if cfg['end'] - cfg['first'] == 384 and not cfg.get('replacements'):
        raise ValueError('full-range match is only for missing technical pairs')
    return clock.run(store, GCSStore(EVIDENCE), cfg, work, index)


def decide(store, cfg, work, index):
    operations.single(cfg)
    verify_protocol(store, cfg)
    if (cfg['first'], cfg['end']) != (0, 384) or cfg.get('previous'):
        raise ValueError('a confirmation decision requires all 384 slots')
    return clock.summarize(store, GCSStore(EVIDENCE), cfg, RULES[SERIES])


OPERATIONS = {'audit': audit, 'clock': play, 'clock-result': decide}

if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
