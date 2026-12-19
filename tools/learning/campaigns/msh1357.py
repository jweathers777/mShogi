"""Matched Chu continuation from the screened width-1024 optimizer checkpoint."""

from pathlib import Path
import subprocess
import sys
import tempfile

from tools.experiments import gcp
from tools.experiments.core import decode, digest, encode
from tools.learning.campaign import jobs, objects
from . import msh1355 as prior

TASK = 'MSH-135.7'
BRANCH = 'codex/msh-135.7-chu-ranking'
STORE = prior.STORE.rsplit('/', 1)[0] + '/ranking-1357-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-135.7/ranking-v1'
APPROVAL = 'John approved MSH-135.7; US$5 hard all-in incremental limit'
NAME = 'msh1357-ranking-v1'
STEPS = 2048
SEEDS = (135701, 135702)
SHARED = 0.78  # $0.03 read audit and $0.75 build, storage, operations and transfers.


def prepare(store, cfg, work, index):
    from . import msh1357_pairs

    return msh1357_pairs.prepare(store, cfg, work, index)


def compare(store, cfg, work, index):
    from . import msh1357_fit

    return msh1357_fit.compare(store, cfg, work, index)


OPERATIONS = dict(prepare=prepare, compare=compare)


def run():
    from tools.learning.campaign import sequence

    store = gcp.GCSStore(STORE)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    image_key = f'builds/{revision}.json'
    if not store.exists(image_key):
        release = objects.get(
            gcp.GCSStore(prior.STORE), 'builds/cefdddfda3813ab2996622de89084ae2ce943572.json'
        )
        tag = release['image'].split('@')[0] + ':msh1357-' + revision[:12]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('msh1357', 'msh1357_pairs', 'msh1357_fit', 'msh1357_eval'):
                path = 'tools/learning/campaigns/' + name + '.py'
                (root / (name + '.py')).write_bytes(
                    subprocess.check_output(['git', 'show', revision + ':' + path])
                )
            (root / 'Dockerfile').write_text(
                'FROM ' + release['image'] + '\nCOPY *.py tools/learning/campaigns/\n'
            )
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
        (artifact,) = build['results']['images']
        if artifact['name'] != tag or build['status'] != 'SUCCESS':
            raise ValueError('incorrect overlay build')
        objects.save(
            store,
            image_key,
            dict(
                revision=revision,
                base=release,
                build=build['id'],
                image=tag.split(':')[0] + '@' + artifact['digest'],
            ),
        )
    release = objects.get(store, image_key)
    cloud = objects.get(gcp.GCSStore(prior.PILOT), 'jobs/msh1352-fit-full/cloud.json')
    cloud.update(max_run_seconds=21600, max_retries=0, vm_hourly_usd=0.211, store_uri=EVIDENCE)
    stages = [
        dict(
            job=NAME + '-' + op,
            cloud=dict(cloud, parallelism=n),
            settings=dict(operation=op, tasks=n, image=release['image']),
            review_after=False,
            reserve_usd=1.305 * n,
        )
        for op, n in (('prepare', 1), ('compare', 2))
    ]
    plan = dict(
        name=NAME,
        task=TASK,
        branch=BRANCH,
        approval=APPROVAL,
        cap_usd=5,
        spent_usd=SHARED,
        active_usd=0,
        charge_from_cleanup=True,
        stages=stages,
    )
    report = sequence.run(sys.modules[__name__], plan)
    local = Path('runs') / TASK
    local.mkdir(parents=True, exist_ok=True)
    charges = []
    for stage in stages:
        key = f"sequences/{NAME}/{stage['job']}/cleanup.json"
        if store.exists(key):
            charges.append(dict(job=stage['job'], **sequence.receipt_charge(objects.get(store, key), stage)))
    report['charges'] = charges
    report['estimated_usd'] = SHARED + sum(c['charged_usd'] for c in charges)
    (local / 'outcome.json').write_bytes(encode(report))
    if report['outcome'] != 'complete':
        raise RuntimeError(report)
    evidence = gcp.GCSStore(EVIDENCE)
    outputs = [objects.fetch(evidence, r) for r in report['completed'][-1]['results']]
    if {r['seed'] for r in outputs} != set(SEEDS):
        raise ValueError('missing continuation seed')
    results = {
        r['seed']: {arm: objects.fetch(store, ref) for arm, ref in r['evaluations'].items()} for r in outputs
    }
    import gzip

    (local / 'evaluations.json.gz').write_bytes(gzip.compress(encode(results), mtime=0))
    objects.save(
        store,
        'closeout.json',
        dict(
            revision=revision,
            release=release,
            plan=plan,
            outcome=report,
            seeds=outputs,
            estimated_usd=SHARED + sum(s['charged_usd'] for s in report['completed']),
        ),
    )


if __name__ == '__main__':
    if sys.argv[1:] == ['run']:
        run()
    else:
        jobs.main(sys.modules[__name__])
