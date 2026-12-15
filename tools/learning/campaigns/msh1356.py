"""Paired diagnosis of early choices in the frozen 1,024-wide Chu screen."""

from concurrent.futures import ThreadPoolExecutor
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile

from tools.experiments import gcp
from tools.experiments.core import decode, digest, encode
from tools.learning.campaign import jobs, objects
from . import msh1355 as prior

TASK = 'MSH-135.6'
BRANCH = 'codex/msh-135.6-chu-trace'
STORE = prior.STORE.rsplit('/', 1)[0] + '/trace-1356-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-135.6/trace-v1'
APPROVAL = 'John approved MSH-135.6 on 2026-12-15, US$10 cap'
NAME = 'msh1356-trace-v1'


def select(game, archived, index):
    turns = game['turns']
    side = int(index['swapped'])
    candidates = [
        i
        for i, t in enumerate(turns[:-3])
        if t['side'] == side
        and t['score'] >= 0
        and turns[i + 1]['score'] >= 500
        and turns[i + 3]['score'] >= 500
    ]
    first = candidates[0] + 1 if candidates else None
    if first != (archived['first'] or {}).get('ply'):
        raise ValueError('archived sustained-disagreement definition differs')
    hit = first is not None and first <= 80
    ply = first if hit else (39 + side)
    t = turns[ply - 1]
    opening = game['settings']['opening']['events']
    before = len(opening) + ply - 1
    record = game['record']
    if (
        record != index['record']
        or record['events'][: len(opening)] != opening
        or t['side'] != side
        or t['evaluator'] != index['model']['sha256']
        or record['events'][before]['command']['action'] != t['action']
    ):
        raise ValueError('screen history or mover mismatch')
    return dict(
        ply=ply,
        first=first,
        hit=hit,
        played=t,
        replies=turns[ply : ply + 3 : 2],
        record=dict(record, events=record['events'][:before]),
    )


def exposure(position, counts, parent):
    from tools.learning import chu_template as chu
    from .msh1355_audit import pack

    active, phase = chu.inputs(pack(position), chu.PIECE_SQUARE, 8)
    rows = {int(x) for x in active.ravel() if x < chu.INPUTS}
    bucket = int(phase[0])

    def describe(ids):
        return [dict(row=i, all=int(counts[:, i].sum()), phase=int(counts[bucket, i])) for i in sorted(ids)]

    return dict(
        phase=bucket, active=describe(rows), added=describe(rows - parent), removed=describe(parent - rows)
    )


def diagnose(case, model, counts):
    from . import msh1355_losses as game, msh1355_panels as panels

    record = case['record']
    played = case['played']['action']
    budget = min(5_000_000, max(400_000, case['played']['nodes'] * 4))
    engines = dict(classical='classical', learned=model)
    roots = {}
    for label, path in engines.items():
        requests = [dict(depth=7, nodes=1_000_000, qscore=True), dict(depth=64, nodes=budget)]
        if label == 'learned':
            requests.extend(dict(depth=7, nodes=1_000_000, scale=s) for s in (0.5, 2))
        roots[label] = panels.probe(path, [dict(req, record=record) for req in requests])
    alternative = roots['classical'][0]['pv'][0]
    parent = exposure(game.prepare(record)['position'], counts, set())
    active = {r['row'] for r in parent['active']}
    children = {}
    for name, action in [('played', played), ('alternative', alternative)]:
        if name == 'alternative' and action == played:
            continue
        node = game.prepare(record, [action])
        child = node['root']['record']['payload']
        result = dict(
            record=child,
            position=node['position'],
            exposure=exposure(node['position'], counts, active),
            search={},
        )
        for label, path in engines.items():
            requests = [
                dict(depth=5, nodes=1_000_000, qscore=True),
                dict(depth=7, nodes=1_000_000),
                dict(depth=64, nodes=budget),
            ]
            result['search'][label] = panels.probe(path, [dict(req, record=child) for req in requests])
        children[name] = result
    # Compare both children and both evaluators at exactly the same depth.
    # Preserve the uncapped-depth node-limited probe, including depth/work censoring.
    live = [
        (c, label, runs[2])
        for c in children.values()
        for label, runs in c['search'].items()
        if runs[2]['terminal'] is None
    ]
    common = min((int(r['depth']) for _, _, r in live), default=None)
    for c in children.values():
        for label, runs in c['search'].items():
            high = runs[2]
            if high['terminal'] is not None or high['depth'] == common:
                pair = high
            elif common:
                pair = panels.probe(engines[label], [dict(record=c['record'], depth=common, nodes=budget)])[0]
            else:
                pair = None
            runs.append(pair)
    if alternative == played:
        children['alternative'] = children['played']
    return dict(
        case,
        alternative=alternative,
        roots=roots,
        children=children,
        budget=budget,
        common_depth=common,
        parent_exposure=parent['active'],
    )


def trace(store, cfg, work, index):
    import numpy as np
    from . import msh1355_panels as panels

    source = gcp.GCSStore(prior.STORE)
    reports = gcp.GCSStore(prior.EVIDENCE)
    evidence = gcp.GCSStore(EVIDENCE)
    closeout = objects.get(source, 'controls/closeout.json')
    inputs = objects.fetch(source, closeout['generation_records'])
    indices = objects.fetch(source, closeout['first_disagreements'])
    cases = {(g['number'], int(g['swapped'])): g for g in indices if g['label'] == 'candidate'}
    model = closeout['selected']['model']
    path = panels.path_for(source, model, work)
    counts = np.asarray(objects.get(source, 'controls/coverage/fold.json.gz')['row_exposures_by_phase'])
    selected = [g for g in inputs if g['label'] == 'candidate' and g['number'] % cfg['tasks'] == index]
    if len(cases) != 32 or len(selected) != 16 or any(g['model'] != model for g in selected):
        raise ValueError('incomplete or incorrect family panel')

    def check(g):
        n, side = g['number'], int(g['swapped'])
        key = f'screen/candidate/{n:03d}/swap-{side}.json.gz'
        raw = gzip.decompress(reports.get(key))
        if digest(raw) != g['evidence_sha256']:
            raise ValueError('wrong screen report')
        case = select(decode(raw), cases[n, side], g)
        case.update(
            number=n,
            family=g['family'],
            side=side,
            game_score=g['score'],
            source=key,
            source_sha256=g['evidence_sha256'],
        )
        result = diagnose(case, path, counts)
        return objects.save(evidence, f'cases/{n:03d}-{side}.json.gz', result)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return dict(model=model, cases=list(pool.map(check, selected)))


OPERATIONS = dict(trace=trace)


def run():
    from tools.learning.campaign import sequence

    source, store = gcp.GCSStore(prior.STORE), gcp.GCSStore(STORE)
    local = Path('runs') / TASK
    local.mkdir(parents=True, exist_ok=True)
    release = objects.get(source, 'builds/cefdddfda3813ab2996622de89084ae2ce943572.json')
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    image_key = 'builds/' + revision + '.json'
    if not store.exists(image_key):
        with tempfile.TemporaryDirectory() as tmp:
            context = Path(tmp)
            module = 'tools/learning/campaigns/msh1356.py'
            (context / 'msh1356.py').write_bytes(
                subprocess.check_output(['git', 'show', revision + ':' + module])
            )
            (context / 'Dockerfile').write_text(f"FROM {release['image']}\nCOPY msh1356.py {module}\n")
            tag = release['image'].split('@')[0] + ':msh1356-' + revision[:12]
            build = decode(
                subprocess.check_output(
                    [
                        'gcloud',
                        'builds',
                        'submit',
                        tmp,
                        '--tag',
                        tag,
                        '--project',
                        'mshogi',
                        '--region',
                        'us-central1',
                        '--timeout',
                        '600s',
                        '--suppress-logs',
                        '--format=json',
                    ]
                )
            )
            (image,) = build['results']['images']
            if build['status'] != 'SUCCESS' or image['name'] != tag:
                raise ValueError('incorrect build result')
            objects.save(
                store,
                image_key,
                dict(
                    image=tag.split(':')[0] + '@' + image['digest'],
                    revision=revision,
                    base=release,
                    build=build['id'],
                ),
            )
    image = objects.get(store, image_key)
    cloud = objects.get(gcp.GCSStore(prior.PILOT), 'jobs/msh1352-fit-full/cloud.json')
    cloud.update(max_run_seconds=21600, max_retries=0, parallelism=2, vm_hourly_usd=0.211, store_uri=EVIDENCE)
    stage = dict(
        job=NAME,
        cloud=cloud,
        settings=dict(image=image['image'], tasks=2, operation='trace'),
        review_after=False,
        reserve_usd=2.61,
    )
    plan = dict(
        task=TASK,
        name=NAME,
        branch=BRANCH,
        approval=APPROVAL,
        cap_usd=10,
        spent_usd=0.75,
        active_usd=0,
        stages=[stage],
        charge_from_cleanup=True,
    )
    report = sequence.run(sys.modules[__name__], plan)
    (local / 'outcome.json').write_bytes(encode(report))
    if report['outcome'] != 'complete':
        raise RuntimeError(report)
    evidence = gcp.GCSStore(EVIDENCE)
    cases = [
        objects.fetch(evidence, ref)
        for result in report['completed'][0]['results']
        for ref in objects.fetch(evidence, result)['cases']
    ]
    if {(r['number'], r['side']) for r in cases} != {(n, s) for n in range(16) for s in (0, 1)} or len(
        cases
    ) != 32:
        raise ValueError('incomplete returned panel')
    (local / 'cases.json.gz').write_bytes(gzip.compress(encode(cases), mtime=0))


if __name__ == '__main__':
    if sys.argv[1:] == ['trace']:
        run()
    else:
        jobs.main(sys.modules[__name__])
