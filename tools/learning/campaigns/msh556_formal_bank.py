"""Identity-only qualification bank audit, including historical self-reservation provenance."""

from collections import Counter, defaultdict
import gzip
import subprocess
import sys

from tools.experiments.core import digest, file_hash
from tools.experiments.gcp import GCSStore
from tools.learning import generate, lifecycle, stack
from tools.learning.campaign import estimate, families, formal, jobs, matches, objects, operations
from . import msh555, msh556, msh556_leaves as leaf, msh556_qualification as q

STORE, EVIDENCE = q.STORE, q.EVIDENCE
APPROVAL = 'MSH-55.6 formal reserve audit at 180da42; formal games require the owner-approved plan'
AUDIT = 'banks/qualification-64m-verified-audit.json'
PROPOSED_PLAN = 'formal/proposed-64m-plan.json'
APPROVED_PLAN = 'formal/owner-approved-64m-plan.json'
SERIES = 'msh556-64m-formal'
DECISIONS = [dict(kind='formal', key='formal/result.json',
                  sha256='245451e2dcacafb2d3091ea36e651deab74c039f6a4b88239faab2e3b2a798e4')]
FEASIBILITY = dict(
    key='reports/confirmation-qualification-feasibility.json',
    sha256='cf9570e83bc4ee74a0ea7987de0912a415fe67165512a0fce2af4131e993cac3',
)
FLAGS = {958, 1082, 1154, 1693, 2582}


def add_trajectories(keys, histories):
    import mshogi_learning as native

    for part in generate.batches(histories, 128):
        for sequence in native.encode_trajectories(part):
            keys.update(generate.input_key(x).hex() for x in sequence)


def successors(rows):
    """Identity projection of every legal child in the historical leaf holdouts."""
    keys = set()
    for part in generate.batches(rows, 128):
        commands = [
            s for row in part for s in ('position startpos', 'move ' + ' '.join(row['moves']), 'legal')
        ]
        result = subprocess.run(
            [matches.ENGINE, '--game', 'chess', 'shell'],
            input='\n'.join(commands + ['quit']) + '\n',
            capture_output=True,
            text=True,
            check=True,
        )
        replies = (line.split() for line in result.stdout.splitlines() if line.startswith('legal '))
        for opening, (_, count, *moves) in zip(part, replies, strict=True):
            if len(moves) != int(count) or not moves:
                raise ValueError('incomplete historical legal successors')
            keys.update(families.identities(dict(moves=opening['moves'] + [m]) for m in moves))
    return keys


def played_trajectory(game, opening):
    """The registered match starts after its forced opening moves."""
    moves = game['moves']
    forced = opening['moves']
    if moves[:len(forced)] != forced:
        raise ValueError('recorded match does not begin with its registered opening')
    return dict(fen=game['initial_fen']), moves, list(range(len(forced), len(moves) + 1))


def historical_observations(early, previous, bootstrap, alias_keys, watched):
    """Restore observed keys hidden by a reservation of the same key in old aggregate ledgers."""
    res = objects.get(previous, 'reservation.json')
    keys = set(objects.fetch(previous, res['past_study']))

    def verified_bytes(store, ref):
        raw = store.get(ref['key'])
        if digest(raw) != ref['sha256']:
            raise ValueError('incorrect historical identity artifact')
        return gzip.decompress(raw)

    # The old table combined blanket reserved roots and observed split masks.
    # Real observations marked only "protected" are independently restored by
    # the seven archived source datasets, including all supplier sample plies.
    probe = {}
    blind = objects.get(bootstrap, 'pv-ranking-v1/reservation.json')
    for table in (res['historical'], blind['aliases']):
        aliases = verified_bytes(bootstrap, table)
        keys.update(aliases[i : i + 32].hex() for i in range(0, len(aliases), 33) if aliases[i + 32] != 4)
        probe[table['key']] = sorted(
            watched.intersection(aliases[i : i + 32].hex() for i in range(0, len(aliases), 33))
        )
    pv = 'pv-ranking-v1/verified/'
    corpus = objects.get(bootstrap, pv + 'corpus.json')
    raw = verified_bytes(bootstrap, corpus['new_aliases'])
    keys.update(raw[i : i + 32].hex() for i in range(0, len(raw), 32))
    keys.update(objects.get(bootstrap, pv + 'prior-successors.json')['inputs'])
    panel = objects.fetch(bootstrap, objects.get(bootstrap, pv + 'reservation.json')['panel'])
    histories = {r['family']: r['moves'] for r in panel}
    judged = objects.fetch(bootstrap, objects.get(bootstrap, pv + 'selection.json')['judgments'])
    keys.update(
        families.identities(
            dict(moves=histories[r['family']] + [m]) for r in judged for m in r.get('judgments', {})
        )
    )
    outcome = objects.get(bootstrap, 'pointwise-formal-v1/qualification-outcome.json')
    observed = set()
    openings = objects.fetch(bootstrap, q.confirm.stages.ORIGINAL)['qualification']
    for role in ('ordered', 'overshoot'):
        ref = dict(outcome[role])
        ref['key'] = 'pointwise-formal-v1/' + ref['key']
        games = objects.fetch(bootstrap, ref)['games']
        # Reconstruct only board identities. Scores and evaluations are unused.
        observed.update(game['index'] for game in games)
        add_trajectories(keys, [played_trajectory(g, openings[g['index']]) for g in games])
    if len(observed) != 488 or max(observed) != 501:
        raise ValueError('incomplete bootstrap formal history')
    keys.update(objects.get(early, 'supply/reserved-successors.json.gz')['keys'])
    for i in range(0, 256, 16):
        for row in objects.get(early, f'supply/sealed-aliases/{i:04}.json.gz'):
            keys.update(s['key'] for s in row['samples'])
    for i in range(4):
        keys.update(objects.get(previous, f'history/{i}.json.gz')['keys'])
    basis = objects.fetch(early, res['old_corpus'])
    for ref in basis['suppliers']:
        if not ref['key'].startswith(('supply/old/', 'supply/self/')):
            raise ValueError('unexpected historical study')
        games = objects.fetch(early, ref)['games']
        add_trajectories(
            keys,
            [
                (
                    dict(moves=g['opening']['moves']),
                    g['game']['moves'],
                    list(range(len(g['game']['moves']) + 1)),
                )
                for g in games
                if g['opening']['role'] == 'validation'
            ],
        )
    hold = [
        r
        for k in ('monitor', 'panel', 'development', 'attribution', 'spares')
        for r in objects.fetch(previous, res['banks'][k])
    ]
    keys.update(successors(hold))
    for n in (4096, 8192):
        study = objects.get(previous, f'study/{n}/corpus.json')
        keys.update(objects.fetch(previous, study['monitor_keys']))
    probe['prior_observations'] = sorted(keys & watched)
    for name in ('protected', 'protected_roots'):
        probe[name] = sorted(watched.intersection(objects.fetch(previous, res[name])))
    probe['historical_study_anchors_and_branches'] = sorted(
        watched.intersection(q.scale.earlier_study_keys(previous))
    )
    return keys & alias_keys, probe


def tactical_roots():
    """The four historically exposed bootstrap tactical roots."""
    return [
        dict(id='tactic-back-rank', fen='4r1k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1', moves=[]),
        dict(id='tactic-smothered', fen='6rk/6pp/8/4N3/8/8/5PPP/6K1 w - - 0 1', moves=[]),
        dict(id='tactic-scholar', moves='e2e4 e7e5 f1c4 b8c6 d1h5 g8f6'.split()),
        dict(id='tactic-diagonal', moves='b1a3 e7e5 f2f3 a7a6 g2g4'.split()),
    ]


def structural_aliases(prior, candidates, catalog, fixed):
    """Reservation keys of all original linked source members, including alternate terminal boards."""
    families.link(prior, candidates)
    registered = {r['id']: (r['family'], q.confirm.position(r)) for r in catalog}
    found = {
        r['id'] for r in prior + candidates if registered.get(r['id']) == (r['family'], q.confirm.position(r))
    }
    if set(registered) != found:
        raise ValueError('the historical v1 family union did not reproduce the formal catalogue')
    target_families = {r['family'] for r in fixed}
    structural = {r[k] for r in candidates if r['family'] in target_families for k in ('root', 'prefix')}
    return structural


def original_formal_aliases(bootstrap, early, catalog, fixed, pool):
    """Recover structural self-reservations in the exact first-iteration family union."""
    base = objects.fetch(bootstrap, q.confirm.stages.ORIGINAL)
    prior = list(base['exposed']) + list(base['performance']) + list(base['development'])
    for k in ('convergence-v1/fresh-openings-v2.json.gz', 'pv-ranking-v1/verified/bank-b.json.gz'):
        prior.extend(objects.get(bootstrap, k)['development'])
    prior.extend(objects.get(bootstrap, 'convergence-v1/move-panel.json'))
    pv = objects.get(bootstrap, 'pv-ranking-v1/verified/reservation.json')
    prior.extend(objects.fetch(bootstrap, pv['panel']))
    prior.extend(tactical_roots())
    prior.extend(base['starts'])
    prior.extend(base['qualification'])

    def first_candidate(row):
        name = row['id']
        return name.startswith('human-2013-02-') or (
            name.startswith('legal-') and name[6:].isdecimal() and 556000000 <= int(name[6:]) < 556004096
        )

    candidates = [dict(r) for r in pool if first_candidate(r)]
    families.annotate(prior)
    families.annotate(candidates)
    structural = structural_aliases(prior, candidates, catalog, fixed)
    first_masks = objects.fetch(early, objects.get(early, 'reservation.json')['protected'])
    if not structural.issubset(first_masks):
        raise ValueError('a claimed formal self-reservation was absent from the registration mask')
    return structural


def choose(rows, indexes, paths, roots, excluded, maximum=1500):
    """Remove intersections in either direction, then retain the original in-source order."""
    owners = defaultdict(set)
    for i in indexes:
        f = rows[i]['family']
        for k in roots[f]:
            owners[k].add(f)
    cross = set()
    for i in indexes:
        f = rows[i]['family']
        for k in paths[f] | roots[f]:
            others = owners.get(k, set()) - {f}
            if others:
                cross.update(others)
                cross.add(f)
    freq = Counter(rows[i]['family'] for i in indexes)
    rejected = excluded | cross
    eligible = [i for i in indexes if rows[i]['family'] not in rejected and freq[rows[i]['family']] == 1]
    by_source = defaultdict(list)
    for i in eligible:
        by_source[families.source(rows[i])].append(i)
    order = [families.source(r) for r in rows[:maximum]]
    quotas = Counter(order)
    enough = all(len(by_source[s]) >= count for s, count in quotas.items())
    pools = {s: iter(v) for s, v in by_source.items()}
    chosen = [next(pools[s]) for s in order] if enough else []
    return chosen, eligible, cross


def confirmation_inputs(store, reference):
    """Check both encodings of the exact 210 newly recovered C1 sibling boards."""
    import numpy as np
    from tools.learning import shards

    report = objects.fetch(store, reference)
    boards = report['boards']
    converted = {}
    for row in boards:
        source = row['inputs']
        native = generate.input_key(source).hex()
        record = q.confirm.stages.pack_classical(
            dict(inputs=source, side='white', result_to_move=0.5, teacher_cp=0, ply=0), 0, 0
        )
        packed = shards.keys(np.frombuffer(record, shards.CHESS))[0].tobytes()
        if native != row['native'] or packed.hex() != row['packed'] or native in converted:
            raise ValueError('confirmation sibling board encoding differs')
        converted[native] = packed
    if len(boards) != 210 or len({i for r in boards for i in r['slots']}) != 18:
        raise ValueError('unexpected recovered confirmation sibling cohort')
    return boards, converted


def audit(store, cfg, work, index):
    operations.single(cfg)
    regression_result = objects.fetch(store, cfg['classical_regression'])
    if (
        cfg['classical_regression']['key'] != f'clocks/{q.SERIES}.json'
        or regression_result['action'] != 'measured'
        or len(regression_result['rows']) != 384
    ):
        raise ValueError('hold formal spending after a clear or unfinished classical regression')
    previous, early, bootstrap = (GCSStore(p) for p in (leaf.STORE, msh556.STORE, msh555.STORE))
    feasibility = objects.fetch(store, FEASIBILITY)['formal']
    prior_result = objects.fetch(
        previous,
        dict(
            key='formal/result.json',
            sha256='56d6b515e8a84cf1edd980b544f89dfcfdfa7e39459065347390e35c86183623',
        ),
    )
    prior_played = {r['i'] for r in prior_result['rows']} | set(prior_result['overshoot_indexes'])
    catalog_ref = dict(
        key=prior_result['settings']['openings_key'], sha256=prior_result['settings']['openings_sha256']
    )
    all_rows = objects.fetch(previous, catalog_ref)['qualification']
    early_reservation = objects.fetch(early, objects.get(previous, 'reservation.json')['previous'])
    if objects.fetch(early, early_reservation['banks']['qualification']) != all_rows:
        raise ValueError('the first and second campaigns refer to different formal reservations')
    indexes = feasibility['provisional_indexes_in_original_order']
    if (
        len(all_rows) != 3200
        or len(prior_played) != 906
        or len(indexes) != 2289
        or sorted(set(indexes)) != indexes
        or set(indexes) != set(range(3200)) - prior_played - FLAGS
        or [families.source(r) for r in all_rows] != ['book', 'legal', 'human', 'legal'] * 800
        or set(indexes) != set(feasibility['ordered_unplayed_indexes']) - FLAGS
    ):
        raise ValueError('formal history changed')
    fixed = [all_rows[i] for i in indexes]
    aliases = {r['id']: q.confirm.position(r) for r in fixed}
    families.annotate(fixed)
    alias_keys = {r[k] for r in fixed for k in ('family', 'root', 'prefix')}
    original = objects.fetch(bootstrap, q.confirm.stages.ORIGINAL)['qualification']
    reopen = {
        'formal': aliases,
        'first/qualification': aliases,
        'bootstrap/qualification': {
            r['id']: q.confirm.position(r)
            for r in original[502:]
            if aliases.get(r['id']) == q.confirm.position(r)
        },
    }

    # Earlier datasets retain the original catalogue row and stored family, including
    # a different family identifier in older copies of the same book or legal line.
    def identities(rows):
        return {r['id']: (r['family'], q.confirm.position(r)) for r in rows}

    reserve_families = identities(fixed)
    older_families = identities(r for r in original[502:] if r['id'] in reopen['bootstrap/qualification'])
    bootstrap_datasets = {
        '46a000109b9bf46b0a48164873cac1d7efb8cdaf036f91d1264a5341407cf3c3',
        '71bcb3faed21134099bc80fca3ba3ac82ce56e99b9a90f153e16f1e0c19e1e20',
        '9ac677d7bc5a2933282090e895f90b475ffce7ee7080220f7451b5f516545515',
    }

    def own_reservation(dataset, opening):
        lookup = (
            reserve_families
            if dataset == leaf.APPROVED['dataset']
            else older_families if dataset in bootstrap_datasets else {}
        )
        return lookup.get(opening['id']) == (opening['family'], q.confirm.position(opening))

    archived, keys, counts, banks = q.historical_inputs(store, cfg, own_reservation)
    regression = objects.get(store, q.AUDIT)
    first_regression = objects.get(store, 'banks/independent-regression-audit.json')
    banks.extend(
        (first_regression['bank'], first_regression['spares'], regression['bank'], regression['spares'])
    )
    archived.extend(tactical_roots())
    pool, pool_ref = q.siblings(store, cfg)
    own_sibling_masks = original_formal_aliases(bootstrap, early, all_rows, fixed, pool)
    alias_keys.update(own_sibling_masks)
    prior, candidates, blocked, roles = q.scale.opening_history(
        store,
        banks,
        archived=archived,
        reopen=reopen,
        formal_alias_keys=alias_keys,
        pool=pool,
        include_superseded=True,
    )
    boards, converted = confirmation_inputs(store, cfg['confirmation_supplement'])
    watched = set(converted)
    restored, probe = historical_observations(early, previous, bootstrap, alias_keys, watched)
    probe['archived_training_supplier_held_and_reserved_inputs'] = sorted(watched.intersection(keys))
    # These archived reservation rows were reopened only for their own formal audit.
    probe['reopened_formal_reservation_roots'] = sorted(watched.intersection(r['root'] for r in fixed))
    blocked.update(keys | restored)
    paths, roots, excluded, occupied, protected, branches, prior_plies = q.confirm.path_audit(
        store,
        cfg,
        work,
        prior,
        candidates,
        fixed,
        blocked,
        targets_only=True,
        watched=set(converted.values()),
    )
    historic_hits = {k for hits in probe.values() for k in hits}
    fitted_hits = {k for branch in branches.values() for k in branch['watched_hits']}
    affected = sorted(
        {
            i
            for row in boards
            if row['native'] in historic_hits or row['packed'] in fitted_hits
            for i in row['slots']
        }
    )
    supplement = dict(
        source=cfg['confirmation_supplement'],
        keys=len(boards),
        historical_hits=probe,
        packed_hits={n: v['watched_hits'] for n, v in branches.items()},
        affected_slots=affected,
        usable=not affected,
    )
    chosen, eligible, cross = choose(all_rows, indexes, paths, roots, excluded)

    def sources(indices):
        return dict(Counter(families.source(all_rows[i]) for i in indices))

    eligible_set, chosen_set = set(eligible), set(chosen)
    prior_families = {r['family'] for r in prior}
    details = []
    for i in indexes:
        f = all_rows[i]['family']
        details.append(
            dict(
                i=i,
                id=all_rows[i]['id'],
                family=f,
                source=families.source(all_rows[i]),
                eligible=i in eligible_set,
                selected=i in chosen_set,
                prior_family=f in prior_families,
                path_hits=len(paths[f] & occupied),
                reverse_hits=len(roots[f] & protected),
                crossing_reserve=f in cross,
            )
        )
    result = dict(
        confirmation_supplement=supplement,
        original=catalog_ref,
        original_store=leaf.STORE,
        feasibility=FEASIBILITY,
        settings=cfg,
        candidates=len(indexes),
        eligible_by_source=sources(eligible),
        selected_by_source=sources(chosen),
        allocated=len(chosen),
        original_indices=chosen,
        flags=sorted(FLAGS),
        prior_played=906,
        source_pattern=['book', 'legal', 'human', 'legal'],
        archive=counts,
        branches=branches,
        pool_manifest=pool_ref,
        pool_rows=len(pool),
        archived_inputs=len(keys),
        independent_historical_alias_hits=len(restored),
        historical_own_sibling_mask_keys=len(own_sibling_masks),
        protected_roles={k: len(v) for k, v in roles.items()},
        prior_banks=banks,
        previous_all_plies=prior_plies,
        previous_root_inputs=len(blocked),
        slot_audit=details,
    )
    if chosen:
        bank = [dict(all_rows[i], source=families.source(all_rows[i]), original_index=i) for i in chosen]
        if (
            sources(chosen) != {'book': 375, 'legal': 750, 'human': 375}
            or len({r['family'] for r in bank}) != 1500
        ):
            raise ValueError('invalid allocation')
        result['bank'] = objects.save(store, 'banks/qualification-64m.json.gz', bank)
        candidate = objects.get(store, 'candidates/stage4.json')['carry']
        if candidate['model'] != q.confirm.CARRY:
            raise ValueError('64M candidate identity changed')
        players = {'carry': candidate, 'F1': {'model': stack.F1}}
        runtime_cfg = dict(players=players, clock='60+0.6')
        installed = matches.install(store, runtime_cfg, work)
        runtime = matches.portable(
            matches.config(
                'series',
                dict(id='catalog', moves=[]),
                [installed['carry'], installed['F1']],
                False,
                runtime_cfg,
            )
        )
        confirmation = objects.get(
            GCSStore(EVIDENCE), 'matches/' + q.confirm.SERIES + '/carry/configuration.json'
        )
        if runtime != confirmation['config'] or file_hash(matches.RUNNER) != confirmation['runner_sha256']:
            raise ValueError('formal runtime must match the independent confirmation')
        result['runtime'] = dict(
            config=runtime,
            runner_sha256=file_hash(matches.RUNNER),
            image=cfg['image'],
            players=players,
            opponent_generation=msh555.F1,
        )
    return objects.save(store, AUDIT, result)


def check_approved(store, cfg, work):
    """Only John's approved copy of the exact plan can authorize the formal runner."""
    if cfg['plan']['key'] != APPROVED_PLAN:
        raise ValueError('formal games require the separate owner-approved plan')
    if cfg['plan']['sha256'] != digest(store.get(PROPOSED_PLAN)):
        raise ValueError('owner approval must bind the published proposal digest')
    plan = formal.check(store, cfg)
    audit = objects.fetch(store, plan['audit'])
    if not audit['confirmation_supplement']['usable']:
        raise ValueError('confirmed opening independence requires review before formal play')
    if plan['classical_regression'] != audit['settings']['classical_regression']:
        raise ValueError('formal plan differs from the verified classical regression')
    if (
        plan['audit']['key'] != AUDIT
        or cfg['bank'] != audit['bank']
        or audit['allocated'] != 1500
        or cfg['players'] != audit['runtime']['players']
        or cfg['series'] != SERIES
        or cfg['image'] != audit['runtime']['image']
        or cfg['end'] != 1500
        or cfg['candidates'] != ['carry']
        or cfg['opponent'] != 'F1'
        or cfg['clock'] != '60+0.6'
        or cfg.get('sprt') != estimate.SPRT
        or cfg['slots'] != 2
    ):
        raise ValueError('formal worker differs from the audited bank or opponents')
    if cfg['operation'] == 'formal':
        cloud = objects.get(store, 'jobs/' + cfg['job'] + '/cloud.json')
        if cloud != plan['cloud'] or cfg['tasks'] != 8:
            raise ValueError('formal Batch resources differ from the approved plan')
        if file_hash(matches.RUNNER) != audit['runtime']['runner_sha256']:
            raise ValueError('formal runner executable changed')
        installed = matches.install(store, cfg, work)
        expected = matches.config(
            'series', dict(id='catalog', moves=[]), [installed['carry'], installed['F1']], False, cfg
        )
        if matches.portable(expected) != audit['runtime']['config']:
            raise ValueError('formal opponent, options or time control changed')


def play(store, cfg, work, index):
    check_approved(store, cfg, work)
    return formal.run(store, GCSStore(EVIDENCE), cfg, work, index)


def finish(store, cfg, work, index):
    operations.single(cfg)
    check_approved(store, cfg, work)

    def qualify(result):
        remote = lifecycle.store()
        original = cfg['players']['carry']['generation']
        candidate = lifecycle.read_generation(work, original, remote)
        if candidate['status'] != 'candidate' or candidate['model']['sha256'] != q.confirm.CARRY:
            raise ValueError('qualification record differs from the confirmed export')
        return lifecycle.save_generation(
            work,
            dict(candidate, status='qualified', candidate_generation=original, match=result),
            None,
            remote,
        )

    return formal.finish(store, GCSStore(EVIDENCE), cfg, qualify)


OPERATIONS = {'audit': audit, 'formal': play, 'formal-result': finish}

if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
