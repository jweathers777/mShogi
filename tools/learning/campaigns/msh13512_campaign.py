"""Approved-entry Chu archive comparison. Local simulation and worker tests do not contact GCP."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from tools.experiments import gcp
from tools.experiments.core import decode, digest, encode
from tools.learning import assets
from tools.learning.campaign import jobs, objects, sequence
from . import msh1355 as prior

TASK = 'MSH-135.12'
BRANCH = 'codex/msh-135.12-chu-refit'
NAME = 'msh13512-refit-v1'
STORE = prior.STORE.rsplit('/', 1)[0] + '/refit-13512-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-135.12/refit-v1'
APPROVAL = 'MSH-135.12 / DOC-11, 18 width-64 refits and conditional development play, US$50 total'
CAP, SHARED = 50.0, 1.50
PRIMARY, BASELINE = 'logit-shared-huber', 'cp-local-blend'
CLASSICAL = 'mshogi.chu.material-placement.v1'
CONFIRM = '17ada9b23a45b1dcc0c8e32f41e914f2b630a961ba546d25c3d4393809d0b1dd'


def eligible(catalog, exposed):
    seen = set(exposed)
    bank = []
    for row in catalog:
        if row['family'] not in seen:
            bank.append(row)
            seen.add(row['family'])
            if len(bank) == 72:
                return bank
    raise ValueError('fewer than 72 fresh opening families')


def reserve_bank():
    import numpy as np
    from tools.learning import chu_template as chu, stack
    from . import msh1352 as pilot, msh1355_audit as audit, msh1355_panels as panels

    catalog = [
        decode(l)
        for l in subprocess.check_output(
            [stack.ENGINES / 'selfplay', '--chu-openings', '160', '135213']
        ).splitlines()
    ]
    targets = {v['family'] for v in catalog}
    pilot_store, prior_store = (gcp.GCSStore(p) for p in (prior.PILOT, prior.STORE))
    old = objects.get(pilot_store, 'banks/reservation.json')
    used = {decode(l)['family'] for l in audit.checked(pilot_store, old['openings']).splitlines()}
    used.update(objects.fetch(pilot_store, old['protected']))
    used.update(r['family'] for r in objects.get(prior_store, 'banks/development-60+0.6.json')['openings'])
    for role in ('validation', 'full', 'deep'):
        manifest = objects.get(pilot_store, f'datasets/{role}/manifest.json')
        for part in manifest['raw_parts']:
            for history in objects.fetch(pilot_store, part['paths']):
                used.update(targets.intersection(history['keys']))
    # Prior move panels also include unplayed alternatives.
    for panel in (panels.DEV_PANEL, panels.CONFIRM_PANEL):
        for root in objects.get(prior_store, panel)['roots']:
            values = [root['info'], *root['info']['children']]
            rows = np.zeros(len(values), chu.DTYPE)
            rows['board'] = [r['board'] for r in values]
            rows['side'] = [r['side'] for r in values]
            used.update(digest(k.tobytes()) for k in chu.keys(rows))
    bank = eligible(catalog, used)
    if any(pilot.replay(dict(record=r['record']))[-1]['key'] != r['family'] for r in bank):
        raise ValueError('opening identity differs from native mover-relative board')
    return bank


def publish_file(store, key, path):
    raw = path.read_bytes()
    assets.put(store, key, raw)
    return dict(key=key, sha256=digest(raw))


def prepare(store, cfg, work, index):
    from tools.learning import stack
    from . import msh13512 as fit, msh1355_audit as audit, msh2922 as transfer, msh2923_fit as source

    bank = reserve_bank()
    bank_ref = objects.save(store, 'banks/playing.json.gz', bank)
    source_store = gcp.GCSStore(prior.STORE)
    finalist = objects.get(source_store, 'controls/closeout.json')['selected']
    if finalist['model']['sha256'] != transfer.CHU_ID or finalist['updates'] != 15625:
        raise ValueError('archived finalist changed')
    raw = audit.checked(source_store, finalist['model'])
    if stack.native_parity(raw, work / 'frozen-check', stack.ENGINES / 'mshogi') != 449:
        raise ValueError('archived finalist failed native parity')
    assets.put(store, 'models/' + transfer.CHU_ID + '.nnue', raw)
    fold = source.fold(work)[:3]
    out = work / 'controls'
    fit.execute(SimpleNamespace(output=out, threads=4, arm='controls', bin_dir=stack.ENGINES), fold)
    result = decode((out / 'result.json').read_bytes())
    for item in result['controls'].values():
        sha = item['model']
        if item['native_parity'] != 449:
            raise ValueError('control failed native parity')
        publish_file(store, f'models/{sha}.nnue', out / 'models' / (sha + '.nnue'))
    return dict(
        bank=bank_ref, frozen=finalist['model'], controls=objects.save(store, 'controls.json.gz', result)
    )


def arm_list():
    from . import msh13512 as fit

    return [(s, a) for s in fit.SEEDS for a in fit.ARMS]


def fitting(store, cfg, work, index):
    from tools.learning import stack
    from . import msh13512 as fit, msh2923_fit as source

    fold = source.fold(work)[:3]
    entries = []
    for seed, arm in arm_list()[3 * index : 3 * index + 3]:
        key = f'fits/{seed}/{arm}/result.json.gz'
        if not store.exists(key):
            out = work / f'{seed}-{arm}'
            fit.execute(
                SimpleNamespace(
                    output=out,
                    bin_dir=stack.ENGINES,
                    threads=4,
                    arm=arm,
                    seed=seed,
                    steps=15625,
                    batch=1024,
                    width=64,
                ),
                fold,
            )
            value = decode((out / 'result.json').read_bytes())
            sha = value['model']
            publish_file(store, f'models/{sha}.nnue', out / 'models' / (sha + '.nnue'))
            value['checkpoint'] = publish_file(store, f'fits/{seed}/{arm}/final.pt', out / 'checkpoint.pt')
            objects.save(store, key, value)
        entries.append(dict(key=key, sha256=digest(store.get(key))))
    return entries


def model_file(store, work, identity):
    from . import msh1355_audit as audit

    path = work / (identity + '.nnue')
    path.write_bytes(audit.checked(store, dict(key='models/' + path.name, sha256=identity)))
    return path


def offline(store, cfg, work, index):
    import numpy as np
    from tools.learning import chu_template as chu, stack
    from . import msh13512 as fit, msh13512_analysis as analysis, msh13512_screen as screen
    from . import (
        msh1355_controls as controls,
        msh1355_panels as panels,
        msh2923_fit as source,
        msh2922 as transfer,
    )

    fits = [objects.get(store, f'fits/{s}/{a}/result.json.gz') for s, a in arm_list()]
    effects = analysis.compare(fits)
    summary = objects.save(store, 'effects.json.gz', effects)
    panel = objects.fetch(gcp.GCSStore(prior.STORE), dict(key=panels.CONFIRM_PANEL, sha256=CONFIRM))
    rows = source.fold(work)[0]
    keys = np.unique(chu.keys(rows))
    table, tempo = fit.classical_table(stack.ENGINES / 'chu_study')

    def order(path):
        return screen.ordering(panel['roots'], path.read_bytes(), table, tempo, keys)

    orders, misses = {}, {}
    classical = panels.tactics('classical', ('tactics',))
    controls_report = objects.get(store, 'controls.json.gz')
    references = {
        'frozen': transfer.CHU_ID,
        **{k: v['model'] for k, v in controls_report['controls'].items()},
    }
    for seed in fit.SEEDS:
        orders[str(seed)] = {}
        for arm in (PRIMARY, BASELINE):
            data = next(r for r in fits if (r['seed'], r['arm']) == (seed, arm))
            path = model_file(store, work, data['model'])
            orders[str(seed)][arm] = order(path)
            if arm == PRIMARY:
                misses[str(seed)] = sorted(
                    controls.new_elementary_failures(panels.tactics(path, ('tactics',)), classical)
                )
    result = analysis.score_gate(effects, orders)
    result['new_elementary_misses'] = misses
    result['play'] = result['play'] and not any(misses.values())
    result['effects'] = summary
    result['order'] = objects.save(
        store,
        'ordering.json.gz',
        dict(models=orders, controls={k: order(model_file(store, work, v)) for k, v in references.items()}),
    )
    return objects.save(store, 'offline-decision.json', result)


def matches_worker(store, cfg, work, index):
    from tools.learning import stack
    from tools.learning.campaign import matches
    from . import msh13512 as fit, msh13512_screen as screen, msh2922 as transfer

    series = cfg['series']
    block = cfg['first_task'] + index
    seed = fit.SEEDS[block % 2]
    first = (0 if series == 'finalist' else 48) + (block // 2) * 8
    entrant = objects.get(store, f'fits/{seed}/{PRIMARY}/result.json.gz')['model']
    model_file(store, work, entrant)
    opponent = transfer.CHU_ID if series == 'finalist' else CLASSICAL
    if series == 'finalist':
        model_file(store, work, opponent)
    bank = objects.get(store, 'banks/playing.json.gz')
    path = work / 'opening.jsonl'
    path.write_bytes(b''.join(encode(r) for r in bank))
    cpus = matches.physical_cpus()
    if len(cpus) < 2:
        raise ValueError('missing two physical CPU slots')
    evidence = gcp.GCSStore(EVIDENCE)

    def slot(i):
        args = SimpleNamespace(
            bank=path,
            output=work / 'games',
            models=work,
            binary=stack.ENGINES / 'chu_learned_match',
            candidate=entrant,
            opponent=opponent,
            first=first + 4 * i,
            end=first + 4 * i + 4,
            base_ms=60000,
            increment_ms=600,
            max_plies=2000,
            wall_ms=1452000,
        )
        return screen.play(
            args, prefix=('taskset', '-c', str(cpus[i])), report_store=evidence, series=f'{series}/{seed}'
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        games = [g for values in pool.map(slot, range(2)) for g in values]
    return objects.save(store, f'scores/{series}/{seed}/{first:03d}.json', games)


def game_report(store, cfg, work, index):
    from . import (
        msh13512 as fit,
        msh13512_screen as screen,
        msh13512_analysis as analysis,
        msh2922 as transfer,
    )

    series = cfg['series']
    ids = range(0, 48, 8) if series == 'finalist' else range(48, 72, 8)
    bank = objects.get(store, 'banks/playing.json.gz')
    results = []
    for seed in fit.SEEDS:
        games = []
        entrant = objects.get(store, f'fits/{seed}/{PRIMARY}/result.json.gz')['model']
        expected = transfer.CHU_ID if series == 'finalist' else CLASSICAL
        for first in ids:
            group = objects.get(store, f'scores/{series}/{seed}/{first:03d}.json')
            if sorted((g['number'], g['swap']) for g in group) != [
                (n, s) for n in range(first, first + 8) for s in (0, 1)
            ]:
                raise ValueError('missing or duplicated match slots')
            if any(
                (g['candidate'], g['opponent'], g['family'])
                != (entrant, expected, bank[g['number']]['family'])
                for g in group
            ):
                raise ValueError('incorrect game identities')
            games.extend(group)
        results.append(games)
    if series == 'finalist':
        result = analysis.strength_gate(*results)
    else:
        seeds = [screen.paired_scores(g) for g in results]
        result = dict(
            seeds=seeds,
            recommend_confirmation=all(
                s['lower']['mean'] >= 0.40 and s['lower']['ci95'][1] >= 0.5 for s in seeds
            ),
        )
    return objects.save(store, f'{series}-decision.json', result)


OPERATIONS = dict(prepare=prepare, fit=fitting, offline=offline, play=matches_worker, reduce=game_report)


def plan(image, cloud, rate):
    if not (math.isfinite(rate) and rate > 0) or (cloud['region'], cloud['machine_type']) != (
        'us-central1',
        'c3-standard-4',
    ):
        raise ValueError('need a verified all-in Iowa C3-4 rate')
    disk = cloud.get('boot_disk_gb', 30)
    minimum = 0.202 + 0.005 + disk * 0.000136986
    if rate < minimum:
        raise ValueError(
            f'VM rate omits a component: {disk} GiB disk, VM and IPv4 require at least {minimum:.5f}/h'
        )
    stages = []

    def stage(name, op, n, deadline, condition=None, **settings):
        c = dict(
            cloud,
            max_run_seconds=deadline,
            max_retries=0,
            parallelism=n,
            vm_hourly_usd=rate,
            store_uri=EVIDENCE,
        )
        s = dict(
            job=f'{NAME}-{name}',
            settings=dict(image=image, operation=op, tasks=n, **settings),
            cloud=c,
            review_after=False,
            reserve_usd=math.ceil(1000 * n * (deadline + 600) * rate / 3600) / 1000,
        )
        if condition:
            k, v = condition
            s['continue_if'] = [dict(key=k, equals={v: True})]
        stages.append(s)

    stage('prepare', 'prepare', 1, 3600)
    stage('fits', 'fit', 6, 7200)
    stage('offline', 'offline', 1, 3600, ('offline-decision.json', 'play'))
    for series, blocks in [('finalist', (4, 4, 2, 1, 1)), ('classical', (4, 1, 1))]:
        first = 0
        for n in blocks:
            stage(f'{series}-{first:02d}', 'play', n, 13627, series=series, first_task=first)
            first += n
        condition = ('finalist-decision.json', 'screen_classical') if series == 'finalist' else None
        stage(series + '-decision', 'reduce', 1, 600, condition, series=series)
    return dict(
        name=NAME,
        task=TASK,
        branch=BRANCH,
        approval=APPROVAL,
        cap_usd=CAP,
        spent_usd=SHARED,
        active_usd=0,
        charge_from_cleanup=True,
        stages=stages,
    )


def forecast(plan, report):
    """Estimate the cost to finish all remaining conditional play at the measured per-pair rate."""
    stages = {s['job']: s for s in plan['stages']}
    play = [r for r in report['completed'] if stages[r['job']]['settings']['operation'] == 'play']
    if not play or not report['completed'][-1]['continue_approved']:
        return None
    n = sum(stages[r['job']]['settings']['tasks'] for r in play)
    cost = sum(r['charged_usd'] for r in play) / n
    remaining = plan['stages'][len(report['completed']) :]
    other = sum(s['reserve_usd'] for s in remaining if s['settings']['operation'] != 'play')
    blocks = sum(s['settings']['tasks'] for s in remaining if s['settings']['operation'] == 'play')
    spent = report['spent_usd'] + report['active_usd']
    if cost <= 0 or spent + other + cost * blocks <= plan['cap_usd']:
        return None
    return dict(
        spent_usd=spent,
        budget_usd=plan['cap_usd'],
        affordable_remaining_pairs=max(0, min(blocks, math.floor((plan['cap_usd'] - spent - other) / cost)))
        * 8,
        remaining_pairs=blocks * 8,
        projected_total_usd=round(spent + other + cost * blocks, 2),
    )


def on_checkpoint(store, plan, report):
    completed = report['completed']
    stages = {s['job']: s for s in plan['stages']}
    current = stages[completed[-1]['job']]
    remaining = plan['stages'][len(completed) :] if completed[-1]['continue_approved'] else []
    played = [r for r in completed if stages[r['job']]['settings']['operation'] == 'play']
    scale = current['cloud']['vm_hourly_usd'] / 0.211
    block_cost = (
        (sum(r['charged_usd'] for r in played) / sum(stages[r['job']]['settings']['tasks'] for r in played))
        if played
        else 16 * 0.675 / 64 * scale
    )
    likely = {
        'prepare': 0.10 * scale,
        'fit': 0.15 * scale,
        'offline': 0.20 * scale,
        'play': block_cost,
        'reduce': 0.025 * scale,
    }
    pending = sum(likely[s['settings']['operation']] * s['settings']['tasks'] for s in remaining)
    spent = report['spent_usd'] + report['active_usd']
    point = dict(
        stage=current['job'],
        spent_usd=report['spent_usd'],
        active_usd=report['active_usd'],
        projected_total_usd=round(spent + pending, 2),
        cap_usd=plan['cap_usd'],
        remaining_reservations_usd=round(sum(s['reserve_usd'] for s in remaining), 3),
        next_reserve_usd=remaining[0]['reserve_usd'] if remaining else 0,
        continue_approved=completed[-1]['continue_approved'],
    )
    key = f"cost/{plan['name']}/{current['job']}.json"
    if store.put(key, encode(point)):
        print(encode(point).decode().strip(), flush=True)
    warning = forecast(plan, report)
    if warning and store.put('forecast-warning.json', encode(warning)):
        message = (
            f"Chu study has spent ${warning['spent_usd']:.2f}. The cap covers about "
            f"{warning['affordable_remaining_pairs']} of {warning['remaining_pairs']} remaining pairs. "
            f"Projected total ${warning['projected_total_usd']:.2f}."
        )
        print(message, flush=True)
        if sys.platform == 'darwin':
            try:
                subprocess.run(
                    ['osascript', '-e', f'display notification "{message}" with title "mShogi study budget"'],
                    check=False,
                    timeout=10,
                )
            except (OSError, subprocess.TimeoutExpired) as e:
                print(f'Budget forecast saved. Desktop notification unavailable: {e}', flush=True)


def bounded_run(program, config, reconciled_controller=None, reconciled_singles=None):
    """If the next group cannot fit, admit individual eight-pair workers in the same order."""
    result = sequence.run(program, config, reconciled_controller)
    if result['outcome'] != 'budget':
        return result
    pending = config['stages'][len(result['completed']) :]
    next_stage = pending[0]
    settings = next_stage['settings']
    if settings['operation'] != 'play' or settings['tasks'] == 1:
        return result
    single = (
        math.ceil(
            1000
            * (next_stage['cloud']['max_run_seconds'] + 600)
            * next_stage['cloud']['vm_hourly_usd']
            / 3600
        )
        / 1000
    )
    if result['spent_usd'] + result['active_usd'] + single > config['cap_usd']:
        return result
    stages = []
    for stage in pending:
        cfg = stage['settings']
        if cfg['operation'] != 'play':
            stages.append(stage)
            continue
        reserve = (
            math.ceil(
                1000 * (stage['cloud']['max_run_seconds'] + 600) * stage['cloud']['vm_hourly_usd'] / 3600
            )
            / 1000
        )
        for offset in range(cfg['tasks']):
            stages.append(
                dict(
                    stage,
                    job=stage['job'] + f'-s{offset}',
                    settings=dict(cfg, tasks=1, first_task=cfg['first_task'] + offset),
                    cloud=dict(stage['cloud'], parallelism=1),
                    reserve_usd=reserve,
                )
            )
    smaller = dict(
        config,
        name=config['name'] + '-singles',
        spent_usd=result['spent_usd'],
        active_usd=result['active_usd'],
        stages=stages,
    )
    tail = sequence.run(program, smaller, reconciled_singles)
    return dict(tail, completed=result['completed'] + tail['completed'], initial_plan=result['plan'])


def run(rate, checkpoint, reconciled_controller=None, reconciled_singles=None):
    if not os.environ.get('CODEX_COMPUTATION_ID'):
        raise ValueError('run the approved campaign under codex-computation')
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    if not (math.isfinite(rate) and rate > 0):
        raise ValueError('need a verified all-in hourly rate')
    store = gcp.GCSStore(STORE)
    cloud = objects.get(gcp.GCSStore(prior.PILOT), 'jobs/msh1352-fit-full/cloud.json')
    estimate = plan(prior.PILOT_IMAGE, cloud, rate)
    if SHARED + sum(stage['reserve_usd'] for stage in estimate['stages'][:3]) > CAP:
        raise ValueError('verified rate cannot fund fitting and validation within the cap')
    key = 'builds/' + revision + '.json'
    if not store.exists(key):
        if not store.put('builds/intent.json', encode(dict(revision=revision))):
            raise ValueError('reconcile prior Cloud Build and its charges before resuming')
        with tempfile.TemporaryDirectory() as tmp:
            image = prior.build(
                revision, Path(tmp), controls=True, tag_prefix='msh13512', campaign_tools=True
            )
        objects.save(store, key, image)
    release = objects.get(store, key)
    program = sys.modules[__name__]
    config = plan(release['image'], cloud, rate)
    report = bounded_run(program, config, reconciled_controller, reconciled_singles)
    evidence = gcp.GCSStore(EVIDENCE)
    for stage in report['completed']:
        for ref in stage['results']:
            objects.fetch(evidence, ref)
    if store.exists('forecast-warning.json'):
        report['forecast_warning'] = objects.get(store, 'forecast-warning.json')
    for decision in ('offline', 'finalist', 'classical'):
        key = decision + '-decision.json'
        if store.exists(key):
            report[decision] = objects.get(store, key)
    report['cost_checkpoints'] = [objects.get(store, k) for k in store.list('cost/')]
    report.update(image=release, results=STORE, runs=EVIDENCE)
    tmp = checkpoint.with_suffix('.partial')
    tmp.write_bytes(encode(report))
    tmp.replace(checkpoint)
    if report['outcome'] == 'failure':
        raise RuntimeError(report)


if __name__ == '__main__':
    if sys.argv[1:2] == ['run']:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--vm-hourly-usd', type=float, required=True)
        parser.add_argument('--outcome', type=Path, required=True)
        parser.add_argument('--reconciled-controller', help='prior controller token after confirmed exit')
        parser.add_argument(
            '--reconciled-singles', help='prior single-worker controller token after confirmed exit'
        )
        args = parser.parse_args(sys.argv[2:])
        run(args.vm_hourly_usd, args.outcome, args.reconciled_controller, args.reconciled_singles)
    elif '--manifest' in sys.argv and '--sha256' in sys.argv:
        jobs.main(sys.modules[__name__])
    else:
        raise SystemExit('Use run --help for the bounded controller or supply a Batch worker manifest.')
