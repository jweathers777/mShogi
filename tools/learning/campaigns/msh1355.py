"""MSH-135.5 study of frozen Chu losses and controlled training on pilot data."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

from tools.experiments import gcp
from tools.experiments.core import encode
from tools.learning import assets
from tools.learning.campaign import jobs, objects

PROFILE = 'mshogi.chu.jcsa2019.v1'
PILOT = f'{assets.BUCKET}/chu/{PROFILE}/sources/pilot-1352-v1'
PILOT_EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-135.2/pilot-v1'
STORE = f'{assets.BUCKET}/chu/{PROFILE}/sources/diagnosis-1355-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-135.5/diagnosis-v1'
APPROVAL = 'doc-6, approved 2026-12-14, incremental Chu-only hard cap USD20'
CAP = 20
PILOT_IMAGE = (
    'us-central1-docker.pkg.dev/mshogi/mshogi-experiments/stack@sha256:'
    'e8ad16a98f5c50ecb2e53f381fb7dbf581fb290adc47a887b4506a4ffcd046da'
)
FAMILIES = tuple(round(index * 127 / 7) for index in range(8))
FITS = ('half', 'full', 'deep')


def audit(store, cfg, work, index):
    from . import msh1355_audit

    return msh1355_audit.audit(store, cfg, work)


def losses(store, cfg, work, index):
    from . import msh1355_losses

    return msh1355_losses.losses(store, cfg, work, index)


def widths(store, cfg, work, index):
    from . import msh1355_width

    return msh1355_width.width_fit(store, cfg, work, index)


def controls_operation(name):
    def execute(store, cfg, work, index):
        from . import msh1355_controls

        return getattr(msh1355_controls, name)(store, cfg, work, index)

    return execute


OPERATIONS = dict(audit=audit, losses=losses, widths=widths)
OPERATIONS.update(
    {
        name: controls_operation(name)
        for name in ('prepare', 'training', 'selection', 'replication', 'confirm', 'screen')
    }
)


def build(revision, work, controls=False, tag_prefix='msh1355', campaign_tools=False):
    """Keep the original native engines and compile only the optional instrumented judge."""
    tag = PILOT_IMAGE.split('@')[0] + ':' + tag_prefix + '-' + revision[:12]
    if controls:
        with tempfile.TemporaryFile() as archive:
            subprocess.run(['git', 'archive', revision], stdout=archive, check=True)
            archive.seek(0)
            subprocess.run(['tar', '-x', '-C', str(work)], stdin=archive, check=True)
        docker = (work / 'tools/learning/Dockerfile.stack').read_text().splitlines()
        compiler = next(s for s in docker if s.startswith('FROM rust:'))
        dockerfile = (
            compiler + '\nWORKDIR /src\nCOPY . .\n'
            'RUN cargo build --release --locked -p mshogi-search --features search-study --example chu_study\n'
            'FROM '
            + PILOT_IMAGE
            + '\nCOPY --from=build /src/target/release/examples/chu_study /opt/engines/\n'
            'COPY tools/learning/campaigns/ tools/learning/campaigns/\nCOPY tools/learning/probe_rss.py tools/learning/probe_rss.py\nCOPY docs/m4/chu/fixtures.json docs/m4/chu/fixtures.json\n'
        )
    else:
        files = [
            'tools/learning/campaigns/' + name + '.py'
            for name in ('msh1355', 'msh1355_audit', 'msh1355_losses', 'msh1355_width')
        ]
        files += ['docs/m4/chu/fixtures.json']
        for path in files:
            dest = work / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(subprocess.check_output(['git', 'show', revision + ':' + path]))
        dockerfile = 'FROM ' + PILOT_IMAGE + '\nCOPY tools/ tools/\nCOPY docs/ docs/\n'
    if campaign_tools:
        dockerfile += 'COPY tools/learning/campaign/ tools/learning/campaign/\n'
    (work / 'Dockerfile').write_text(dockerfile)
    result = json.loads(
        subprocess.check_output(
            [
                'gcloud',
                'builds',
                'submit',
                str(work),
                '--tag',
                tag,
                '--project',
                'mshogi',
                '--region',
                'us-central1',
                '--timeout',
                '1800s' if controls else '600s',
                '--format=json',
                '--suppress-logs',
            ]
        )
    )
    (image,) = result['results']['images']
    if result['status'] != 'SUCCESS' or image['name'] != tag:
        raise ValueError('Cloud Build did not produce the requested image')
    return dict(image=tag.split(':')[0] + '@' + image['digest'], build=result['id'], revision=revision)


def plan(image, cloud, name):
    """Reserve each Batch deadline, its boot/cleanup time and the first month of assets."""
    stages = []
    for operation, count, seconds in [('audit', 1, 21600), ('losses', 4, 21600), ('widths', 4, 21600)]:
        config = dict(
            cloud,
            max_run_seconds=seconds,
            max_retries=0,
            parallelism=min(count, 4),
            vm_hourly_usd=0.211,
            store_uri=EVIDENCE,
        )
        reserve = round(count * (seconds + 600) / 3600 * 0.211 + 0.001, 3)
        stages.append(
            dict(
                job=f'{name}-{operation}',
                cloud=config,
                settings=dict(image=image, operation=operation, tasks=count),
                review_after=False,
                reserve_usd=reserve,
            )
        )
    return dict(
        name=name,
        branch='codex/msh-135.5-chu-study',
        task='MSH-135.5',
        approval=APPROVAL,
        cap_usd=CAP,
        spent_usd=0.75,
        active_usd=0,
        stages=stages,
    )


def deliver_summary(name, summary, controls):
    local = Path('runs/MSH-135.5') / name
    local.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=local) as folder:
        path = Path(folder) / 'outcome.json'
        path.write_bytes(encode(summary))
        path.replace(local / path.name)
    print(json.dumps(summary, indent=2), flush=True)
    if summary['outcome'] != 'complete' and not (controls and summary['outcome'] == 'review'):
        raise RuntimeError('Study stopped: ' + summary['outcome'])


def run(revision, controls=False):
    from tools.learning.campaign import sequence

    store = gcp.GCSStore(STORE)
    from . import msh1355_controls as later

    name = later.NAME if controls else 'msh1355-diagnosis-widths-v1'
    base = 'sequences/' + name
    summary_key = base + '/controller-summary-' + revision + '.json'
    if store.exists(summary_key):
        # A previous invocation may have published the immutable result before
        # writing its local handoff. Restoring it does not dispatch any work.
        return deliver_summary(name, objects.get(store, summary_key), controls)
    charged = later.prior_cost(store) if controls else 0
    if controls and charged + later.NEW_SHARED_USD > CAP:
        raise ValueError('build and storage would exceed the approved cap')
    image_key = 'builds/' + revision + '.json'
    if store.exists(image_key):
        release = objects.get(store, image_key)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            release = build(revision, Path(tmp), controls)
        objects.save(store, image_key, release)
    cloud = objects.get(gcp.GCSStore(PILOT), 'jobs/msh1352-fit-full/cloud.json')
    config = later.plan(release['image'], cloud, charged) if controls else plan(release['image'], cloud, name)
    started = time.monotonic()
    report = sequence.run(sys.modules[__name__], config)
    evidence = gcp.GCSStore(EVIDENCE)
    for result in report['completed']:
        for ref in result['results']:
            objects.fetch(evidence, ref)
    charges = []
    for stage in config['stages']:
        key = 'sequences/' + name + '/' + stage['job'] + '/cleanup.json'
        if not store.exists(key):
            continue
        receipt = objects.get(store, key)
        charge = sequence.receipt_charge(receipt, stage)
        charges.append(dict(job=stage['job'], vm_hours_upper=charge['vm_hours_upper'], usd_upper=charge['charged_usd']))
    summary = dict(
        report,
        release=release,
        wall_seconds=time.monotonic() - started,
        conservative_charges=charges,
        usd_upper_with_shared_allowance=config['spent_usd'] + sum(s['usd_upper'] for s in charges),
    )
    if controls and report['outcome'] == 'complete':
        summary['screen'] = later.screen_report(store, evidence)
    if report['outcome'] == 'complete' or (controls and report['outcome'] == 'review'):
        if not store.put(summary_key, encode(summary)):
            summary = objects.get(store, summary_key)
    else:
        objects.save(store, base + '/handoffs/summary-' + uuid.uuid4().hex + '.json', summary)
    deliver_summary(name, summary, controls)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] in ('study', 'controls'):
        revision = subprocess.check_output(
            ['git', 'rev-parse', '--verify', sys.argv[2] + '^{commit}'], text=True
        ).strip()
        if subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() != revision:
            raise ValueError('Controller must run from the named commit')
        run(revision, controls=sys.argv[1] == 'controls')
    else:
        jobs.main(sys.modules[__name__])
