"""Frozen Chess classical regression and formal reserve audit for the 64M export."""

import sys

from tools.experiments.gcp import GCSStore
from tools.learning.campaign import clock, families, jobs, objects, operations
from . import (
    msh555,
    msh556_confirmation as confirm,
    msh556_openings as historical_pool,
    msh556_stage3 as scale,
)

STORE, EVIDENCE = confirm.STORE, confirm.EVIDENCE
APPROVAL = 'John approved the US$6 classical regression and US$0.75 formal-bank audit at 180da42'
SERIES = 'msh556-regression-64m'
AUDIT = 'banks/independent-regression-v2-audit.json'
RULES = {SERIES: confirm.stages.RULES['regression']}
DECISIONS = [
    dict(kind='clock', key='clocks/msh556-regression-64m.json', rule=SERIES,
         sha256='bb45fb1ddeb825df6b3b49b0c081c6383696a56d32eea52e4ebd5ff45402d094'),
]


def historical_inputs(store, cfg, reopen_reserved=None):
    previous = objects.get(store, confirm.AUDIT)
    expected = previous['settings']
    if any(cfg[k] != expected[k] for k in ('datasets', 'archived_datasets')):
        raise ValueError('incomplete training identity inventory')
    archived, keys, counts = confirm.archive_identities(cfg['archived_datasets'], reopen_reserved)
    for k in store.list('clocks/'):
        if k.endswith('-spares.json.gz'):
            archived.extend(objects.get(store, k))
    banks = [objects.get(store, f'banks/stage{n}-audit.json')['bank'] for n in (3, 4)]
    banks.extend((previous['bank'], previous['spares']))
    return archived, keys, counts, banks


def siblings(store, cfg):
    reference = cfg['historical_pool']
    if reference['key'] != historical_pool.MANIFEST:
        raise ValueError('the complete historical sibling inventory is required')
    manifest = objects.fetch(store, reference)
    return objects.fetch(store, manifest['pool']), reference


def audit_regression(store, cfg, work, index):
    operations.single(cfg)
    previous = objects.get(store, 'reservation-v2.json')['banks']['regression']
    fixed = objects.fetch(store, previous)
    aliases = {r['id']: confirm.position(r) for r in fixed}
    reopen = {r + '/regression': aliases for r in ('reservation.json', 'reservation-v2.json')}
    archived, keys, counts, banks = historical_inputs(store, cfg)
    pool, pool_ref = siblings(store, cfg)
    for r in pool:
        r['archival_sibling'] = True
    prior, candidates, blocked, roles = scale.opening_history(
        store, banks, archived=archived, reopen=reopen, pool=pool, include_superseded=True
    )
    blocked.update(keys)
    paths, roots, excluded, occupied, protected, branches, prior_plies = confirm.path_audit(
        store, cfg, work, prior, candidates, fixed, blocked
    )
    candidates = [r for r in candidates if not r.get('archival_sibling')]
    final, bad, used_paths, used_roots = confirm.eligible_bank(
        fixed, candidates, paths, roots, excluded, set(), families.balance, role='regression'
    )

    # Continue the same seeded sequence to provide same-source technical replacements.
    def eligible(role, row):
        f = row['family']
        if f in used_roots or not paths[f].isdisjoint(used_roots) or not roots[f].isdisjoint(used_paths):
            return False
        if families.balance(row) is None:
            return False
        used_paths.update(paths[f])
        used_roots.update(roots[f])
        return True

    spares = families.reserve(
        candidates,
        excluded | {r['family'] for r in fixed + final},
        {'spares': 64},
        ('human', 'legal'),
        lambda r: objects.rank(confirm.stages.SEED, r['id']),
        eligible,
    )['spares']
    if (
        [families.source(r) for r in final] != ['human', 'legal'] * 192
        or len({r['family'] for r in final + spares}) != 512
        or len(roles['formal']) != 3200
        or not used_paths.isdisjoint(occupied)
        or not used_roots.isdisjoint(protected)
    ):
        raise ValueError('incomplete regression opening audit')
    bank = objects.save(store, 'banks/independent-regression-v2.json.gz', final)
    reserve = objects.save(store, 'banks/independent-regression-v2-spares.json.gz', spares)
    return objects.save(
        store,
        AUDIT,
        dict(
            bank=bank,
            spares=reserve,
            original=previous,
            human=192,
            legal=192,
            changes=[
                dict(index=i, source=families.source(fixed[i]), old=fixed[i]['id'], new=final[i]['id'])
                for i in bad
            ],
            protected_roles={k: len(v) for k, v in roles.items()},
            archive=counts,
            archived_inputs=len(keys),
            branches=branches,
            previous_all_plies=prior_plies,
            previous_root_inputs=len(blocked),
            settings=cfg,
            pool_manifest=pool_ref,
            pool_rows=len(pool),
            prior_banks=banks,
            zero_conflicts=True,
        ),
    )


def check_regression(store, cfg):
    audit = objects.get(store, AUDIT)
    candidate = objects.get(store, 'candidates/stage4.json')['carry']
    classical = dict(model=None, frozen_binary=msh555.CLASSICAL_BINARY, generation=msh555.CLASSICAL)
    if (
        not audit['zero_conflicts']
        or cfg['image'] != audit['settings']['image']
        or (audit['human'], audit['legal']) != (192, 192)
        or candidate['model'] != confirm.CARRY
        or cfg['players'] != dict(carry=candidate, classical=classical)
        or cfg['bank'] != audit['bank']
        or cfg['spares'] != audit['spares']
        or cfg['series'] != SERIES
        or cfg['stage'] != SERIES
        or cfg['slots'] != 2
        or cfg['clock'] != '60+0.6'
        or cfg.get('nodes')
        or cfg['opponent'] != 'classical'
        or cfg['candidates'] != ['carry']
        or cfg['sources'] != ['human', 'legal']
    ):
        raise ValueError('regression requires the audited bank and frozen opponent')


def play(store, cfg, work, index):
    check_regression(store, cfg)
    span = cfg['first'], cfg['end']
    if cfg['tasks'] != 8 or span not in ([(0, 384)] if cfg.get('replacements') else [(0, 192), (192, 384)]):
        raise ValueError('unexpected regression allocation')
    return clock.run(store, GCSStore(EVIDENCE), cfg, work, index)


def decide(store, cfg, work, index):
    operations.single(cfg)
    check_regression(store, cfg)
    if (cfg['first'], cfg['end']) != (0, 384) or cfg.get('previous'):
        raise ValueError('regression needs all 384 slots')
    return clock.summarize(store, GCSStore(EVIDENCE), cfg, RULES[SERIES])


OPERATIONS = {
    'historical-pool': historical_pool.reconstruct,
    'audit-regression': audit_regression,
    'clock': play,
    'clock-result': decide,
}

if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
