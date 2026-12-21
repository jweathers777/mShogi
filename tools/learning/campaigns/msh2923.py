"""MSH-292.3 digest-pinned, single Batch stage on the existing Chu learning assets."""

from pathlib import Path
import subprocess
import sys
import tempfile

from tools.experiments import gcp
from tools.experiments.core import decode, encode
from tools.learning.campaign import jobs, objects
from . import msh1355 as prior

TASK = 'MSH-292.3'
BRANCH = 'codex/msh-292.3-chu-initialization'
STORE = prior.STORE.rsplit('/', 1)[0] + '/initialization-2923-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-292.3/initialization-v1'
APPROVAL = 'John approved exactly 12 historical fits; hard incremental US$5 through cleanup'
NAME = 'msh2923-initialization-v1'
SHARED = 0.75
RATE = 0.211
SEEDS = (292301, 292302)
ARMS = ('scratch', 'mapped', 'piece', 'spatial', 'mask', 'continued')
STEPS = (0, 128, 512, 2048)


def compare(store, cfg, work, index):
    from .msh2923_fit import worker

    return worker(store, cfg, work, index)


OPERATIONS = dict(compare=compare)


def release(store, revision):
    key = f'builds/{revision}.json'
    if store.exists(key):
        return objects.get(store, key)
    base = objects.get(gcp.GCSStore(prior.STORE), 'builds/cefdddfda3813ab2996622de89084ae2ce943572.json')
    tag = base['image'].split('@')[0] + ':msh2923-' + revision[:12]
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name in (
            'msh1355_panels',
            'msh2922',
            'msh2922_mapping',
            'msh2923',
            'msh2923_eval',
            'msh2923_fit',
        ):
            fn = name + '.py'
            (root / fn).write_bytes(
                subprocess.check_output(['git', 'show', revision + ':tools/learning/campaigns/' + fn])
            )
        (root / 'Dockerfile').write_text('FROM ' + base['image'] + '\nCOPY *.py tools/learning/campaigns/\n')
        build = decode(
            subprocess.check_output(
                [
                    'gcloud',
                    'builds',
                    'submit',
                    folder,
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
        raise ValueError('image identity differs')
    record = dict(
        revision=revision, base=base, build=build['id'], image=tag.split(':')[0] + '@' + artifact['digest']
    )
    objects.save(store, key, record)
    return record


def run():
    from tools.learning.campaign import sequence

    store = gcp.GCSStore(STORE)
    local = Path('runs') / TASK
    local.mkdir(parents=True, exist_ok=True)
    evidence = gcp.GCSStore(EVIDENCE)
    prior_gap = decode((local / 'prior.json').read_bytes())
    objects.save(evidence, 'prior-gap.json', prior_gap)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    image = release(store, revision)
    cloud = objects.get(gcp.GCSStore(prior.PILOT), 'jobs/msh1352-fit-full/cloud.json')
    cloud.update(max_run_seconds=7200, max_retries=0, parallelism=4, vm_hourly_usd=RATE, store_uri=EVIDENCE)
    if (cloud['region'], cloud['machine_type']) != ('us-central1', 'c3-standard-4'):
        raise ValueError('unexpected machine or region')
    stage = dict(
        job=NAME,
        cloud=cloud,
        settings=dict(operation='compare', tasks=4, image=image['image']),
        review_after=False,
        reserve_usd=1.83,
    )
    plan = dict(
        name=NAME,
        task=TASK,
        branch=BRANCH,
        approval=APPROVAL,
        cap_usd=5.0,
        spent_usd=SHARED,
        active_usd=0,
        charge_from_cleanup=True,
        stages=[stage],
    )
    report = sequence.run(sys.modules[__name__], plan)
    cleanup_key = f'sequences/{NAME}/{NAME}/cleanup.json'
    if store.exists(cleanup_key):
        receipt = objects.get(store, cleanup_key)
        report['cleanup'] = receipt
        report['estimated_usd'] = SHARED + sequence.receipt_charge(receipt, stage)['charged_usd']
    (local / 'outcome.json').write_bytes(encode(report))
    if report['outcome'] != 'complete' or not report['cleanup']['verified_absent']:
        raise RuntimeError(report)
    outputs = [objects.fetch(evidence, r) for r in report['completed'][0]['results']]
    indices = {(r['seed'], arm): refs for r in outputs for arm, refs in r['arms'].items()}
    if set(indices) != {(s, a) for s in SEEDS for a in ARMS}:
        raise ValueError('incomplete set of fits')
    import gzip

    results = {}
    for (seed, arm), refs in indices.items():
        curve = [objects.fetch(store, ref) for ref in refs]
        if tuple(r['step'] for r in curve) != STEPS or any(
            r['seed'] != seed
            or r['arm'] != arm
            or not r['bounds']['native_safe']
            or r['fixture_parity'] != 449
            or r['archive_parity'] != 32
            for r in curve
        ):
            raise ValueError('incomplete checkpoint evidence')
        results[f'{seed}/{arm}'] = curve
    results['frozen'] = objects.get(store, 'diagnostics/frozen.json.gz')
    (local / 'curves.json.gz').write_bytes(gzip.compress(encode(results), mtime=0))
    objects.save(
        store,
        'closeout.json',
        dict(
            image=image,
            outputs=outputs,
            plan=plan,
            report=report,
            frozen_chu=results['frozen']['identity'],
            prior_diagnostic=EVIDENCE + '/prior-gap.json',
        ),
    )


if __name__ == '__main__':
    if sys.argv[1:] == ['run']:
        run()
    else:
        jobs.main(sys.modules[__name__])
