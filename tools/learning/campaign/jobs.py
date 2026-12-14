"""Batch jobs of a campaign: submission, completion events and the worker.

A campaign module (the program) defines `STORE`, `EVIDENCE`, `APPROVAL` and
`OPERATIONS`, a map from operation name to `function(store, cfg, work, index)`.
It ends with `jobs.main(sys.modules[__name__])`. Then:

- `python -m PROGRAM submit --job NAME --settings S.json --cloud C.json`
  publishes the settings under `STORE/jobs/NAME/`, submits the job and waits
  for its terminal Pub/Sub event;
- `python -m PROGRAM wait --job NAME` reconnects to a submitted job;
- the Batch task runs `python -m PROGRAM --manifest URI --sha256 DIGEST`.

The worker writes each task result to `EVIDENCE/jobs/NAME/task-NNNNN.json`.
"""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from tools.experiments import gcp
from tools.experiments.core import decode, digest, encode
from tools.learning import assets
from . import objects


def settings(uri, identity):
    """The exact settings bytes that a Batch task names."""
    bucket, key = gcp.parse_uri(uri)
    data = gcp.GCSStore(f'gs://{bucket}').get(key)
    if digest(data) != assets.checked_id(identity):
        raise ValueError('Batch settings checksum mismatch')
    return decode(data)


def configuration(cloud):
    cloud = dict(cloud)
    cloud.setdefault('notification_topic', f"projects/{cloud['project']}/topics/mshogi-batch-events")
    return gcp.validate_config(cloud)


def wait(store, name):
    """Check once on entry, then wake on the job's terminal event."""
    key = f'jobs/{name}'
    cloud = decode(store.get(key + '/cloud.json'))
    try:
        result = gcp.wait_for_completion(name, cloud)
    except gcp.BatchJobFailed as failure:
        # Keep the real terminal event when a worker failed.
        result = failure.result
    job = result['job']
    receipt = dict(
        name=job['name'],
        uid=job['uid'],
        state=job['status']['state'],
        completion_source=result['completion_source'],
        notification=result['notification'],
        topic=cloud['notification_topic'],
    )
    target = key + '/completion.json'
    if store.exists(target):
        prior = decode(store.get(target))
        if (prior['uid'], prior['state']) != (receipt['uid'], receipt['state']):
            raise ValueError('stored completion belongs to a different job')
        return prior
    objects.save(store, target, receipt)
    return receipt


def submit(program, name, values, cloud, *, labels=None):
    store = gcp.GCSStore(program.STORE)
    key = f'jobs/{name}'
    cfg = dict(values, job=name, store=program.STORE, evidence=program.EVIDENCE,
               approval=program.APPROVAL)
    cloud = configuration(dict(cloud, store_uri=program.EVIDENCE))
    raw = encode(cfg)
    uri = f'{program.STORE}/{key}/settings.json'
    command = ['-m', program.__spec__.name, '--manifest', uri, '--sha256', digest(raw)]
    spec = gcp.batch_config(uri, cfg['image'], cloud, cfg['tasks'], command)
    spec['labels'].update(labels or {})
    assets.put(store, key + '/settings.json', raw)
    objects.save(store, key + '/cloud.json', cloud)
    objects.save(store, key + '/batch.json', spec)
    if store.exists(key + '/completion.json'):
        return objects.get(store, key + '/completion.json')
    # Commit intent before the side effect. A lost submit response must never
    # create a second paid job. Recovery attaches to the exact recorded job;
    # an absent job after an intent needs explicit reconciliation.
    if store.put(key + '/submission.json', encode(dict(sha256=digest(encode(spec))))):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'batch.json'
            path.write_bytes(encode(spec))
            subprocess.run(['gcloud', 'batch', 'jobs', 'submit', name, '--project', cloud['project'],
                            '--location', cloud['region'], '--config', str(path)], check=True)
    observed = gcp.status_job(name, cloud['project'], cloud['region'])
    expected = spec['taskGroups'][0]['taskSpec']['runnables']
    if (observed['taskGroups'][0]['taskSpec']['runnables'] != expected or
            any(observed.get('labels', {}).get(k) != v for k, v in (labels or {}).items())):
        raise ValueError('Existing Batch job does not match the recorded submission')
    return wait(store, name)


def work(program, manifest, sha256):
    cfg = settings(manifest, sha256)
    if (cfg['store'], cfg['evidence'], cfg['approval']) != (
            program.STORE, program.EVIDENCE, program.APPROVAL):
        raise ValueError('campaign identity differs')
    index = int(os.environ.get('BATCH_TASK_INDEX', '0'))
    if not 0 <= index < cfg['tasks']:
        raise ValueError('invalid task index')
    operation = program.OPERATIONS.get(cfg['operation'])
    if operation is None:
        raise ValueError(f"unknown operation: {cfg['operation']}")
    store, evidence = gcp.GCSStore(program.STORE), gcp.GCSStore(program.EVIDENCE)
    with tempfile.TemporaryDirectory() as folder:
        result = operation(store, cfg, Path(folder), index)
    assets.put(evidence, f"jobs/{cfg['job']}/task-{index:05d}.json", encode(result))
    return result


def main(program, argv=None):
    parser = argparse.ArgumentParser(description=program.__doc__)
    parser.add_argument('--manifest')
    parser.add_argument('--sha256')
    actions = parser.add_subparsers(dest='action')
    launch = actions.add_parser('submit', help='publish, submit and wait for one job')
    launch.add_argument('--job', required=True)
    launch.add_argument('--settings', type=Path, required=True)
    launch.add_argument('--cloud', type=Path, required=True)
    monitor = actions.add_parser('wait', help='reconnect to a submitted job')
    monitor.add_argument('--job', required=True)
    sequence = actions.add_parser('sequence', help='run an approved sequence to its next decision')
    sequence.add_argument('--plan', type=Path, required=True)
    sequence.add_argument('--reconciled-controller', help='old controller token, only after confirming it has stopped')
    extra = getattr(program, 'commands', None)
    if extra:
        extra(actions)
    args = parser.parse_args(argv)
    # Agent-launched cloud commands return only after durable callback registration.
    # The supervised child executes this same entry point without wrapping twice.
    owner = os.environ.get('CODEX_THREAD_ID') or os.environ.get('CODEX_SESSION_ID')
    if args.action in ('submit', 'wait', 'sequence') and owner and not os.environ.get('CODEX_COMPUTATION_ID'):
        launcher = Path.home() / '.local/bin/codex-computation'
        if not launcher.is_file():
            parser.error('Install the shared Codex computation launcher before starting cloud work')
        name = decode(args.plan.read_bytes())['name'] if args.action == 'sequence' else args.job
        prefix = 'sequences' if args.action == 'sequence' else 'jobs'
        checkpoint = program.STORE + '/' + prefix + '/' + name
        command = [str(launcher), 'launch', '--id', 'cloud-' + digest(checkpoint.encode())[:24],
                   '--thread', owner, '--checkpoint', checkpoint,
                   '--', sys.executable, '-m', program.__spec__.name,
                   *(sys.argv[1:] if argv is None else argv)]
        subprocess.run(command, check=True)
        return
    if args.action is None:
        if not (args.manifest and args.sha256):
            parser.error('a worker needs --manifest and --sha256')
        print(encode(work(program, args.manifest, args.sha256)).decode(), flush=True)
        return
    if args.action == 'sequence':
        from . import sequence
        result = sequence.run(program, decode(args.plan.read_bytes()), args.reconciled_controller)
        print(encode(result).decode(), flush=True)
        if result['outcome'] == 'failure':
            sys.exit(1)
        return
    if args.action == 'submit':
        result = submit(program, args.job, decode(args.settings.read_bytes()),
                        decode(args.cloud.read_bytes()))
    elif args.action == 'wait':
        result = wait(gcp.GCSStore(program.STORE), args.job)
    else:
        print(encode(program.command(args)).decode(), flush=True)
        return
    print(encode(result).decode(), flush=True)
    if result['state'] != 'SUCCEEDED':
        sys.exit(1)
