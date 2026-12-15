"""MSH-135.5 controlled training, native move selection, replication and conditional development play."""

from pathlib import Path

from tools.experiments import gcp
from tools.experiments.core import digest, encode
from tools.learning import assets
from tools.learning.campaign import objects
from . import msh1355 as study

PREVIOUS = (
    'sequences/msh1355-diagnosis-widths-v1/controller-summary-5dd08839bcaf62cb6232f261fd17f7453e902124.json'
)
NAME = 'msh1355-controls-v1'
NEW_SHARED_USD = 0.80


def plan(image, cloud, spent):
    stages = []
    for operation, count in [
        ('prepare', 1),
        ('training', 4),
        ('selection', 1),
        ('replication', 2),
        ('confirm', 1),
        ('screen', 4),
    ]:
        config = dict(
            cloud,
            max_run_seconds=21600,
            max_retries=0,
            parallelism=count,
            vm_hourly_usd=0.211,
            store_uri=study.EVIDENCE,
        )
        stage = dict(
            job=NAME + '-' + operation,
            cloud=config,
            settings=dict(image=image, operation=operation, tasks=count),
            review_after=False,
            reserve_usd=round(count * 22200 / 3600 * 0.211 + 0.001, 3),
        )
        if operation == 'confirm':
            stage['continue_if'] = [dict(key='controls/screen-decision.json', equals=dict(play=True))]
        stages.append(stage)
    total = spent + NEW_SHARED_USD
    if total + sum(s['reserve_usd'] for s in stages) > study.CAP:
        raise ValueError('remaining approved cap cannot cover the controls campaign')
    return dict(
        name=NAME,
        branch='codex/msh-135.5-chu-study',
        task='MSH-135.5',
        approval=study.APPROVAL,
        cap_usd=study.CAP,
        charge_from_cleanup=True,
        spent_usd=total,
        active_usd=0,
        stages=stages,
    )


def prior_cost(store):
    prior = objects.get(store, PREVIOUS)
    if prior['outcome'] != 'complete' or prior['active_usd'] or len(prior['conservative_charges']) != 3:
        raise ValueError('prior cloud ledger is unsettled')
    for charge in prior['conservative_charges']:
        key = 'sequences/msh1355-diagnosis-widths-v1/' + charge['job'] + '/cleanup.json'
        r = objects.get(store, key)
        if not r['verified_absent'] or any(r['remaining_' + t] for t in ('jobs', 'vms', 'disks')):
            raise ValueError('prior resources remain')
    return prior['usd_upper_with_shared_allowance']


def prepare(store, cfg, work, index):
    from . import msh1355_panels as panels, msh1355_training as training, msh1355_audit as audit
    from tools.learning import chu_template as chu, template, shards
    import torch

    torch.set_num_threads(3)
    pilot = gcp.GCSStore(study.PILOT)
    result = panels.prepare(store, cfg, work, index)
    result['search'] = panels.search_audit(store, cfg, work, index)
    roots = objects.get(store, panels.DEV_PANEL)['roots']
    base = objects.get(pilot, 'fits/full/fit.json')
    # Share the already verified pilot export with the historical match adapter.
    raw = audit.checked(pilot, base['model'])
    assets.put(store, base['model']['key'], raw)
    valid = shards.dataset(audit.local_shards(pilot, base['validation_shards'], work, 'calibration'))[1]
    result['widths'] = {}
    for width in training.WIDTHS:
        key = f'controls/width-diagnostics/{width}.json.gz'
        if store.exists(key):
            result['widths'][str(width)] = dict(key=key, sha256=digest(store.get(key)))
            continue
        ref = (
            base['model']
            if width == 64
            else objects.get(store, f'fits/width-{width}-s1352/fit.json')['model']
        )
        path = panels.path_for(store, ref, work)
        out = work / str(width)
        out.mkdir()
        state = training.load_original(width, pilot, store, out)
        shape, _, _, p = template.decode(Path(path).read_bytes())
        torch.manual_seed(1352)
        net = chu.make(width)
        movement = {
            name: dict(
                rms_delta=float((state['model'][name] - val).square().mean().sqrt()),
                max_abs_delta=float((state['model'][name] - val).abs().max()),
            )
            for name, val in net.state_dict().items()
        }
        net.load_state_dict(state['model'])
        if template.export(net) != Path(path).read_bytes():
            raise ValueError('archived width float/int mismatch')
        model = dict(
            id=ref['sha256'],
            checkpoint=(
                objects.get(pilot, 'checkpoints/full/update-000015625.json')['latest.pt']
                if width == 64
                else objects.get(store, f'fits/width-{width}-s1352/fit.json')['checkpoint']
            ),
            model=net,
            rows=p['rows'].reshape(-1, width),
            bias=p['bias'],
            head=p['head'],
            offset=p['head_bias'][0],
            config=state['spec']['config'],
            movement_from_initialization=movement,
        )
        details = audit.describe(valid, model)
        report = dict(
            held=details,
            speed=panels.speed(path),
            sibling_scores=panels.siblings(path, roots, net),
            actual=panels.panel_scores(path, roots, {}, repeats=3),
            authored=panels.authored(path),
            cache=panels.cache_proxy(path, roots),
            suites=panels.tactics(path),
        )
        result['widths'][str(width)] = objects.save(
            store, f'controls/width-diagnostics/{width}.json.gz', report
        )
    ck = 'controls/width-diagnostics/classical.json.gz'
    if store.exists(ck):
        result['classical'] = dict(key=ck, sha256=digest(store.get(ck)))
    else:
        report = dict(
            speed=panels.speed('classical'),
            suites=panels.tactics('classical'),
            actual=panels.panel_scores('classical', roots, {}, repeats=3),
            cache=panels.cache_proxy('classical', roots),
            authored=panels.authored('classical'),
        )
        result['classical'] = objects.save(store, 'controls/width-diagnostics/classical.json.gz', report)
    result['teacher'] = objects.save(
        store, 'controls/teacher-agreement.json', objects.get(pilot, 'calibration/score-and-labels.json')
    )
    return result


def training(store, cfg, work, index):
    from . import msh1355_training as t

    return t.train(store, cfg, work, index)


def candidate(store, spec, updates):
    from .msh1355_training import arm_id

    key = f'controls/fits/{arm_id(spec)}/step-{updates:07}.json'
    row = objects.get(store, key)
    return dict(spec=spec, updates=updates, model=row['model'], checkpoint=row['checkpoint'])


def selection(store, cfg, work, index):
    from . import msh1355_training as t, msh1355_panels as p

    roots = objects.get(store, p.DEV_PANEL)['roots']
    baseline = objects.get(store, 'controls/width-diagnostics/64.json.gz')['actual']
    classes = objects.get(store, 'controls/width-diagnostics/classical.json.gz')['suites']
    results = {}
    cache = {}
    for specs in t.groups():
        for spec in specs:
            name = t.arm_id(spec)
            curve = objects.get(store, f'controls/fits/{name}/curve.json')
            measurements = []
            for e in curve['curve']:
                key = f"controls/moves/{name}-{e['updates']}.json.gz"
                if store.exists(key):
                    measurements.append(objects.get(store, key))
                    continue
                model = p.path_for(store, e['model'], work)
                actual = p.panel_scores(model, roots, cache)
                summary = dict(
                    candidate=candidate(store, spec, e['updates']),
                    held_mae=e['held_mae'],
                    train_mse=e['train_mse'],
                    held_mse=e['held_mse'],
                    actual=actual,
                    advantage_over_pilot=contrast(baseline, actual),
                )
                objects.save(store, key, summary)
                measurements.append(summary)
            results[name] = measurements
    # Compare exact optimizer exposure for each contrast. For checkpoint tuning use
    # only the development families. The sealed panel cannot influence the leader.
    choices = []
    for width in t.WIDTHS:
        for component in (t.COMPONENTS if width == 64 else ('plain',)):
            if (width, component) == (64, 'plain'):
                continue
            if component == 'linear':
                continue
            spec = t.arm(width, component)
            for i, entry in enumerate(results[t.arm_id(spec)]):
                control = results[t.arm_id(t.arm())][i]
                advantage = contrast(control['actual'], entry['actual'])
                choices.append(
                    dict(
                        candidate=entry['candidate'],
                        control=control['candidate'],
                        contrast=advantage,
                        pilot=entry['advantage_over_pilot'],
                    )
                )
    choices.sort(
        key=lambda c: (-c['contrast']['mean'], c['candidate']['updates'], c['candidate']['spec']['width'])
    )
    best_component = next(
        c for c in choices if c['candidate']['spec']['change'] in ('squared', 'phase', 'bypass')
    )
    # Screen eligibility is assessed on actual finite-time performance and
    # independent forcing answers. Keep even the best losing contrast for replication.
    leading = choices[0]
    eligible = False
    for c in choices:
        if c['contrast']['mean'] <= 0:
            break
        if c['pilot']['mean'] <= 0:
            continue
        path = p.path_for(store, c['candidate']['model'], work)
        suites = p.tactics(path)
        c['suites'] = suites
        if not new_elementary_failures(suites, classes):
            leading = c
            eligible = True
            break
    record = dict(
        leading=leading, development_eligible=eligible, best_component=best_component, choices=choices
    )
    objects.save(store, 'controls/selection.json', record)
    return dict(selection=record, curves=objects.save(store, 'controls/development-curves.json.gz', results))


def new_elementary_failures(observed, classical):
    return {m['case'] for m in observed['tactics']['misses']} - {
        m['case'] for m in classical['tactics']['misses']
    }


def contrast(control, test):
    from .msh1355_panels import paired_interval

    a, b = control['families'], test['families']
    if set(a) != set(b):
        raise ValueError('move panels are not paired by family')
    return paired_interval([a[k] - b[k] for k in sorted(a)])


def replication(store, cfg, work, index):
    from . import msh1355_training as t

    selection = objects.get(store, 'controls/selection.json')
    choice = selection['leading']
    if index == 0:
        specs = [dict(choice[k]['spec'], seed=2605) for k in ('control', 'candidate')]
    else:
        component = selection['best_component']['candidate']['spec']['change']
        specs = [t.arm(256, component), t.arm(256)]
    return t.train(store, cfg, work, index, specs=specs)


def confirm(store, cfg, work, index):
    from . import msh1355_panels as p, msh1355_training as t
    from tools.learning import chu_template as chu, template

    choice = objects.get(store, 'controls/selection.json')
    leader = choice['leading']
    roots = objects.get(store, p.CONFIRM_PANEL)['roots']
    base = objects.get(gcp.GCSStore(study.PILOT), 'fits/full/fit.json')['model']
    cache = {}
    baseline = p.panel_scores(p.path_for(store, base, work), roots, cache, repeats=3)
    classical = objects.get(store, 'controls/width-diagnostics/classical.json.gz')['suites']
    seeds = {}
    for seed in (1352, 2605):
        sides = {}
        for label in ('candidate', 'control'):
            selected = leader[label]
            spec = dict(selected['spec'], seed=seed)
            model = candidate(store, spec, selected['updates'])
            path = p.path_for(store, model['model'], work)
            raw = Path(path).read_bytes()
            shape = template.decode(raw)[0]
            net = chu.make(
                shape['width'],
                activation=shape['activation'],
                bypass=shape['bypass'],
                output_buckets=shape['output_buckets'],
            )
            net.load_state_dict(t.fetch_checkpoint(store, model['checkpoint'], work)['model'])
            if template.export(net) != raw:
                raise ValueError('finalist checkpoint differs from its export')
            sides[label] = dict(
                candidate=model,
                actual=p.panel_scores(path, roots, cache, repeats=3),
                siblings=p.siblings(path, roots, net.eval()),
                authored=p.authored(path),
                suites=p.tactics(path),
            )
        candidate_run = sides['candidate']
        seeds[str(seed)] = dict(
            arms=sides,
            contrast=contrast(sides['control']['actual'], candidate_run['actual']),
            versus_pilot=contrast(baseline, candidate_run['actual']),
            elementary_misses=sorted(new_elementary_failures(candidate_run['suites'], classical)),
        )
    component = choice['best_component']['candidate']
    component_result = {}
    for ch in ['plain', component['spec']['change']]:
        item = candidate(store, t.arm(256, ch), component['updates'])
        component_result[ch] = p.panel_scores(p.path_for(store, item['model'], work), roots, cache)
    diagnosed = objects.get(store, 'controls/search-audit.json.gz')['roots']
    # Each loss produces a distinct root, including the two colors and three fits
    # of one family. Use the same keys for all models, and bootstrap whole families.
    repair_roots = [dict(r, phase=f"{r['fit']}-{r['side']}", reference=r['alternative']) for r in diagnosed]
    repair_base = p.panel_scores(p.path_for(store, base, work), repair_roots, {})
    repairs = {}
    repair_runs = {'pilot': repair_base}
    for seed in ('1352', '2605'):
        finalist = seeds[seed]['arms']['candidate']['candidate']['model']
        repair_runs[seed] = p.panel_scores(p.path_for(store, finalist, work), repair_roots, {})
        repairs[seed] = contrast(repair_base, repair_runs[seed])
    repair_ref = objects.save(store, 'controls/diagnosed-move-repairs.json.gz', repair_runs)
    play = (
        choice['development_eligible']
        and all(
            v['contrast']['mean'] > 0 and v['versus_pilot']['mean'] > 0 and not v['elementary_misses']
            for v in seeds.values()
        )
        and all(r['mean'] > 0 for r in repairs.values())
    )
    first = seeds['1352']['arms']['candidate']['candidate']
    speed = p.speed(p.path_for(store, first['model'], work))
    details = objects.save(
        store,
        'controls/confirmation.json.gz',
        dict(
            seeds=seeds,
            pilot=baseline,
            diagnosed=repairs,
            diagnosed_runs=repair_ref,
            second_width=component_result,
            speed=speed,
        ),
    )
    decision = dict(
        play=play,
        selected=first,
        pilot=base,
        details=details,
        repair_advantages=repairs,
        confirm_advantages={k: v['contrast'] for k, v in seeds.items()},
    )
    objects.save(store, 'controls/screen-decision.json', decision)
    return decision


def screen(store, cfg, work, index):
    from . import msh1352 as pilot

    decision = objects.get(store, 'controls/screen-decision.json')
    if not decision['play']:
        raise ValueError('preliminary screen conditions were not met')
    bank = objects.get(store, 'banks/development-60+0.6.json')['openings']
    if len(bank) != 16 or len({o['family'] for o in bank}) != 16:
        raise ValueError('invalid fixed screen bank')
    raw = b''.join(encode(o) for o in bank)
    key = 'controls/screen/openings.jsonl'
    assets.put(store, key, raw)
    reservation = objects.save(
        store,
        'controls/screen/reservation.json',
        dict(openings=dict(key=key, sha256=digest(raw)), screen=[0, 16]),
    )
    label, model = ('pilot', decision['pilot']) if index < 2 else ('candidate', decision['selected']['model'])
    return pilot.screen(
        store,
        dict(reservation=reservation, model=model, first=0, name=label),
        work,
        index % 2,
        evidence_uri=study.EVIDENCE,
    )


def screen_report(store, evidence):
    """Jointly resample common opening families, retaining missing-score bounds."""
    import random
    import statistics

    bank = objects.get(store, 'banks/development-60+0.6.json')['openings']
    scores = {}
    wdl = {}
    depth = {}
    seconds = {}
    for label in ('pilot', 'candidate'):
        pairs = []
        wdl[label] = dict(wins=0, draws=0, losses=0, unscored=0)
        depth[label] = {}
        seconds[label] = 0.0
        for n in range(16):
            pair = []
            for swap in range(2):
                r = objects.get(evidence, f'screen/{label}/{n:03d}/swap-{swap}.result.json')
                if (r['family'], r['number'], r['swapped']) != (bank[n]['family'], n, bool(swap)):
                    raise ValueError('replayed game family or side mismatch')
                s = r['score']
                pair.append(s)
                wdl[label][{0: 'losses', 0.5: 'draws', 1: 'wins', None: 'unscored'}[s]] += 1
                seconds[label] += r['seconds']
                for k, v in r['depth_by_side_phase'].items():
                    side, phase, completed = k.split('/')
                    actor = 'entrant' if int(side) == swap else 'classical'
                    key = f'{actor}/{phase}/{completed}'
                    depth[label][key] = depth[label].get(key, 0) + v
            pairs.append(pair)
        scores[label] = pairs

    def bounds(p):
        return [
            sum(s for s in p if s is not None) / 2,
            (sum(s for s in p if s is not None) + p.count(None)) / 2,
        ]

    intervals = {label: [bounds(p) for p in pairs] for label, pairs in scores.items()}
    contrast_bounds = [
        [c[0] - b[1], c[1] - b[0]] for c, b in zip(intervals['candidate'], intervals['pilot'], strict=True)
    ]
    complete = [i for i in range(16) if all(None not in scores[l][i] for l in scores)]
    rng = random.Random(13553)
    differences = []
    absolute = []
    if complete:
        for _ in range(10000):
            sample = rng.choices(complete, k=len(complete))
            differences.append(statistics.mean(contrast_bounds[i][0] for i in sample))
            absolute.append(statistics.mean(intervals['candidate'][i][0] for i in sample))

    def ci(series):
        if not series:
            return None
        ordered = sorted(series)
        return [ordered[249], ordered[9749]]

    nonzero = sum(sum(s or 0 for s in p) > 0 for p in scores['candidate'])
    n_complete = sum(None not in p for p in scores['candidate'])
    nonzero_complete = sum(None not in p and sum(p) > 0 for p in scores['candidate'])
    upper = (1 - 0.05 ** (1 / n_complete)) if n_complete and nonzero_complete == 0 else None
    return dict(
        raw=scores,
        wdl=wdl,
        complete_paired_families=complete,
        candidate_pair_bounds=intervals['candidate'],
        contrast_bounds=contrast_bounds,
        family_paired_95=ci(differences),
        candidate_score_95=ci(absolute),
        families_with_points=nonzero,
        zero_positive_families_upper95=upper,
        all_positive_families_lower95=(
            0.05 ** (1 / n_complete) if n_complete and nonzero_complete == n_complete else None
        ),
        elapsed_seconds=seconds,
        depth=depth,
    )
