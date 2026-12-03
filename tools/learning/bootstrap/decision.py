"""Aggregate independent Chess opening pairs and retain a selected generation."""

from concurrent.futures import ThreadPoolExecutor
import math
import statistics

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, lifecycle
from tools.strength import stats
from . import generation


def read_pairs(store, evidence, catalog, cfg, name, first, end, partition, *, equal_nodes=False):
    series = cfg['series']
    raw = evidence.get(f'matches/{series}/{name}/configuration.json')
    protocol = decode(raw)
    if (
        protocol['partition'],
        protocol['candidate'],
        protocol['openings_sha256'],
        protocol['slots'],
        protocol['image'],
    ) != (
        partition,
        name,
        cfg['openings_sha256'],
        cfg['slots'],
        cfg.get('match_image', cfg['image']),
    ):
        raise ValueError(
            'batch evidence belongs to a different candidate, opening set, image or density'
        )
    controls = protocol['config']
    model = decode(store.get(f'fits/{name}.json'))['run']['model_id']
    baseline = decode(store.get('baseline.json'))['settings']
    first_engine, second_engine = controls['engines']
    if (
        first_engine['model_identity'],
        first_engine['model_sha256'],
        second_engine['model_identity'],
        second_engine['executable_sha256'],
    ) != (model, model, baseline['evaluator'], baseline['binary_sha256']):
        raise ValueError(
            'comparison did not use the selected export and frozen classical executable'
        )
    expected_work = dict(nodes=50_000 if equal_nodes else None, depth=None, movetime_ms=None)
    expected_clock = (
        'untimed'
        if equal_nodes
        else {'increment': {'initial_ns': [60_000_000_000] * 2, 'increment_ns': 600_000_000}}
    )
    if controls['work'] != expected_work or controls['time_control'] != expected_clock:
        raise ValueError('strength evidence uses the wrong effective clock or work limits')
    identity = digest(raw)

    def read(i):
        row = decode(evidence.get(f'matches/{series}/{name}/{i:05}/pair.json'))
        if row.get('configuration_sha256') != identity:
            raise ValueError('pair does not belong to the requested measurement configuration')
        opening = catalog[partition][i]
        if (row['i'], row['opening'], row['family']) != (i, opening['id'], opening['family']):
            raise ValueError(f'wrong pair identity at {series}/{i}')
        return row

    with ThreadPoolExecutor(12) as pool:
        return list(pool.map(read, range(first, end)))


def strength(rows):
    admitted = [r for r in rows if r['pair_score'] is not None]
    counts = stats.pentanomial([r['pair_score'] for r in admitted])
    games = [v for r in admitted for v in r['scores']]
    return dict(
        pentanomial=counts,
        wdl=[games.count(1), games.count(0.5), games.count(0)],
        unscored_pairs=len(rows) - len(admitted),
        **stats.estimate(counts),
    )


def rank(tables, speed):
    names = list(tables)
    common = [
        i
        for i in range(len(tables[names[0]]))
        if all(tables[n][i]['pair_score'] is not None for n in names)
    ]
    if not common:
        raise ValueError('no common completed pairs')
    scores = {n: [tables[n][i]['pair_score'] for i in common] for n in names}
    best = max(names, key=lambda n: statistics.mean(scores[n]))
    differences = {}
    for name in names:
        diff = [x - y for x, y in zip(scores[best], scores[name], strict=True)]
        differences[name] = dict(
            mean=statistics.mean(diff), se=statistics.stdev(diff) / math.sqrt(len(diff))
        )
    eligible = [n for n in names if differences[n]['mean'] <= differences[n]['se']]
    chosen = max(eligible, key=speed.__getitem__)
    by_source = {}
    for n, rows in tables.items():
        by_source[n] = {
            origin: strength([r for r in rows if r['opening'].startswith(origin + '-')])
            for origin in ('book', 'legal')
        }
    return dict(
        selected=chosen,
        common=len(common),
        paired_differences=differences,
        candidate_nps=speed,
        enters_qualification=statistics.mean(scores[chosen]) >= stats.expected_score(10),
        estimates={n: strength(rows) for n, rows in tables.items()},
        common_scores={n: statistics.mean(v) for n, v in scores.items()},
        by_opening_source=by_source,
    )


def investment(store, model):
    audit = decode(store.get('audit/decision.json'))['measures']
    fits = decode(store.get('fits/decision.json'))
    regret = audit['regret_reduction']
    better_moves = regret['mean'] >= regret['se']
    calibrated = audit['calibration_strong']['mean'] < audit['calibration_weak']['mean']
    if better_moves and calibrated:
        return dict(
            action='stronger-trajectories',
            regret=regret,
            calibration_strong=audit['calibration_strong'],
            calibration_weak=audit['calibration_weak'],
        )
    if better_moves and store.exists('fits/arm-costs.json'):
        costs = decode(store.get('fits/arm-costs.json'))
        families = fits['corpus']['phase_families']
        phase = min(families['weak'], key=lambda p: families['weak'][p] + families['strong'][p])
        rate = {a: families[a][phase] / costs[a] for a in ('strong', 'weak')}
        if rate['strong'] >= 1.25 * rate['weak']:
            return dict(
                action='stronger-trajectories',
                material=phase,
                families_per_dollar=rate,
                regret=regret,
            )
    mismatch = fits['audit_errors'][model]['teacher_minus_learner']
    brier = audit['deep_minus_medium_brier']
    if mismatch['mean'] > 0 and brier['mean'] <= brier['se']:
        return dict(action='selective-relabel', paired_mismatch=mismatch, outcome_change=brier)
    gain = fits['prefix_minus_full']
    reference = decode(store.get('fits/full64.json'))['metrics']
    gap = reference['validation']['mse'] - reference['training']['mse']
    if gain['mean'] >= gain['se'] and gap > 0:
        return dict(action='more-coverage', coverage_gain=gain, generalization_gap=gap)
    return dict(action='stop', coverage_gain=gain, generalization_gap=gap, paired_mismatch=mismatch)


def fixed_work(store, cfg, work, evidence):
    cat = generation.load_catalog(store, cfg)
    result = {}
    for name in cfg['candidates']:
        rows = read_pairs(
            store,
            evidence,
            cat,
            cfg,
            name,
            cfg['first'],
            cfg['end'],
            'development',
            equal_nodes=True,
        )
        result[name] = strength(rows)
    assets.put(store, f'diagnostics/{cfg["series"]}.json', encode(result))
    return result


def development(store, cfg, work, evidence):
    cat = generation.load_catalog(store, cfg)
    names = cfg['candidates']
    results = {
        name: read_pairs(store, evidence, cat, cfg, name, cfg['first'], cfg['end'], 'development')
        for name in names
    }
    speed = {}
    for name in names:
        source = cfg.get('parent_names', {}).get(name, name)
        perf = decode(evidence.get(f'diagnostics/{source}/performance.json'))
        samples = perf['fixed_work'][str(cfg['slots'])][0]
        speed[name] = statistics.median(v['nps'] for v in samples)
    result = rank(results, speed)
    if not result['enters_qualification']:
        result['research_decision'] = (
            dict(action='stop') if cfg['first'] >= 192 else investment(store, result['selected'])
        )
    assets.put(store, f'development/{cfg["series"]}.json', encode(result))
    return result


def selection(store, cfg, work, evidence):
    from . import fitting

    summary = decode(store.get(f'development/{cfg["series"]}.json'))
    if not summary['enters_qualification']:
        raise ValueError('development rule does not select a final candidate')
    name = summary['selected']
    fit = decode(store.get(f'fits/{name}.json'))
    run = fit['run']
    remote = lifecycle.store()
    provenance, _ = lifecycle.read_model_export(work, run['model_id'], run['export_id'], remote)
    record = dict(
        status='candidate',
        engine_revision=cfg['candidate_revision'],
        parent_generation=fit['settings']['parent_generation'],
        candidate_generation=None,
        model=dict(sha256=run['model_id'], export_id=run['export_id']),
        datasets=provenance['training']['datasets'],
        match=None,
        settings=dict(
            image=cfg['candidate_image'], development=cfg['series'], evidence=cfg['evidence']
        ),
    )
    selected = lifecycle.save_generation(work, record, None, remote)
    # This create-only pointer fixes the sole model before any test predictions are read.
    assets.put(
        store,
        'final-selection.json',
        encode(dict(candidate=name, id=selected, model=record['model'])),
    )
    if store.exists('final-test.json'):
        return decode(store.get('final-test.json'))
    cfg_model = fit['settings']
    spec, state = lifecycle.read_checkpoint(
        work, run['training_id'], run['checkpoint_step'], remote
    )
    model = fitting.network.make_network(cfg_model['width'], cfg_model['topology'])
    model.load_state_dict(state['model'])
    root = work / 'datasets'
    common = assets.cloud(fitting.network.GAME, fitting.network.PROFILE)
    assets.fetch(root, cfg_model['validation_dataset'], common)
    lineage = list(assets.ancestry(root, [cfg_model['validation_dataset']]))
    rows, clipped = fitting.assess(model, lineage, 'test')
    result = dict(
        generation=selected,
        model=run['model_id'],
        checkpoint=run['checkpoint_step'],
        metrics=fitting.summarize(rows),
        clipped=clipped,
    )
    assets.put(store, 'final-test.json', encode(result))
    return result


def formal_prefix(rows):
    sprt = stats.Sprt(elo0=0, elo1=10, alpha=0.05, beta=0.05, min_pairs=30)
    counts = [0] * 5
    status = sprt.status(counts)
    prefix = []
    for row in rows:
        prefix.append(row)
        if row['pair_score'] is None:
            continue
        category = stats.pentanomial([row['pair_score']]).index(1)
        counts[category] += 1
        status = sprt.status(counts)
        if status['decision'] is not None:
            break
    return dict(prefix=len(prefix), overshoot=len(rows) - len(prefix), **status, **strength(prefix))
