"""Run a fixed approved list of campaign jobs, with one final decision boundary.

Plans and completed steps are immutable campaign objects. Submission intent is
recorded by jobs.submit before dispatch. Restart never invents a new job name.
There is deliberately no Codex call here: the shared operator supervises this
whole command, including routine transitions and resource cleanup.
"""

from datetime import datetime
import math
import os
from pathlib import Path
import re
import socket
import tempfile
import time
import uuid

from tools.experiments import gcp
from tools.experiments.core import decode, digest, encode
from tools.strength import anchor_cloud
from . import jobs, objects


def money(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError('Costs must be finite nonnegative USD amounts')
    return value


def receipt_charge(receipt, stage):
    """Bound cost through verified deletion, retaining the reservation if creation time is unavailable."""
    if not receipt['verified_absent'] or any(receipt['remaining_' + k] for k in ('jobs', 'vms', 'disks')):
        raise ValueError('Compute charge needs verified resource removal')
    created = (receipt.get('owned_job') or {}).get('createTime')
    if not created:
        return dict(vm_hours_upper=None, charged_usd=stage['reserve_usd'])
    start = datetime.fromisoformat(created.replace('Z', '+00:00')).timestamp()
    hours = money((receipt['at_epoch'] - start) * stage['settings']['tasks'] / 3600)
    return dict(vm_hours_upper=hours, charged_usd=hours * stage['cloud']['vm_hourly_usd'])


def validate(program, plan):
    if plan['approval'] != program.APPROVAL or not plan['task'] or not plan['branch']:
        raise ValueError('The plan must name the campaign approval, task and branch')
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,61}[a-z0-9]', plan['name']):
        raise ValueError('Invalid sequence name')
    money(plan['cap_usd'])
    money(plan['spent_usd'])
    money(plan['active_usd'])
    if not plan['stages']:
        raise ValueError('A sequence needs at least one approved stage')
    names = set()
    for stage in plan['stages']:
        name, cfg = stage['job'], stage['settings']
        cloud = jobs.configuration(dict(stage['cloud'], store_uri=program.EVIDENCE))
        # Reuse the maintained mShogi cleanup implementation, which owns this project.
        if cloud['project'] != 'mshogi':
            raise ValueError('Campaign cleanup is scoped to the mshogi project')
        gcp.batch_config(program.STORE + '/plan', cfg['image'], cloud, cfg['tasks'], ['-m', 'worker'])
        if name in names or not re.fullmatch(r'[a-z][a-z0-9-]{0,61}[a-z0-9]', name):
            raise ValueError('Stage job names must be distinct valid Batch IDs')
        names.add(name)
        if cfg['operation'] not in program.OPERATIONS:
            raise ValueError('Unknown campaign operation')
        # Charge the full approved reservation, not the optimistic elapsed cost.
        # Include retries and a provisioning/cleanup allowance in the estimate.
        minimum = cfg['tasks'] * (cloud['max_retries'] + 1) * (
            cloud['max_run_seconds'] + 600) / 3600 * cloud['vm_hourly_usd']
        if money(stage['reserve_usd']) < minimum:
            raise ValueError('Stage reservation is below its conservative compute estimate')
        if not isinstance(stage['review_after'], bool):
            raise ValueError('Every stage must specify its review boundary')
        for condition in stage.get('continue_if', []):
            if not isinstance(condition['equals'], dict) or not condition['equals']:
                raise ValueError('A continuation condition needs expected fields')
    return plan


def clean(store, key, stage, owner, completion):
    """Use the existing owned-job deletion and VM/disk absence verification."""
    target = key + '/cleanup.json'
    if store.exists(target):
        return objects.get(store, target)
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        try:
            anchor_cloud.cleanup(stage['job'], stage['cloud']['region'], owner, out,
                                 bool(completion), owner_label='codex-sequence')
        finally:
            path = out / 'cleanup.json'
            if path.exists():
                value = decode(path.read_bytes())
                # Preserve failures without preventing a later cleanup attempt.
                suffix = '/cleanup.json' if value['verified_absent'] else '/cleanup-failed-' + uuid.uuid4().hex + '.json'
                objects.save(store, key + suffix, value)
    return value


def run(program, plan, reconciled_controller=None):
    validate(program, plan)
    store = gcp.GCSStore(program.STORE)
    base = 'sequences/' + plan['name']
    objects.save(store, base + '/plan.json', plan)
    claim = encode(dict(controller=uuid.uuid4().hex, host=socket.gethostname(), pid=os.getpid(),
                        started=time.time(), computation=os.environ.get('CODEX_COMPUTATION_ID')))
    claim_key = base + '/controller.json'
    if reconciled_controller is not None:
        prior = store.get(claim_key)
        if decode(prior)['controller'] != reconciled_controller:
            raise ValueError('The old controller claim changed; refusing takeover')
        store.delete(claim_key, prior)
    if not store.put(claim_key, claim):
        raise RuntimeError('Sequence controller already claimed; reconcile the old controller before resuming')
    try:
        return execute(program, plan, store, gcp.GCSStore(program.EVIDENCE), base)
    finally:
        store.delete(claim_key, claim)


def execute(program, plan, store, evidence, base):
    owner = digest(encode(plan))[:32]
    spent = plan['spent_usd']
    report = dict(task=plan['task'], branch=plan['branch'], approval=plan['approval'],
                  plan=program.STORE + '/' + base + '/plan.json', completed=[],
                  spent_usd=spent, active_usd=plan['active_usd'], outcome='complete')
    try:
        for stage in plan['stages']:
            key = base + '/' + stage['job']
            if store.exists(key + '/result.json'):
                result = objects.get(store, key + '/result.json')
            else:
                report['next_job'] = stage['job']
                report['next_reserve_usd'] = stage['reserve_usd']
                if spent + plan['active_usd'] + stage['reserve_usd'] > plan['cap_usd']:
                    report['outcome'] = 'budget'
                    break
                # Charge before dispatch, including uncertainty around submission.
                report['active_usd'] = plan['active_usd'] + stage['reserve_usd']
                completion = None
                try:
                    completion = jobs.submit(program, stage['job'], stage['settings'], stage['cloud'],
                                             labels={'codex-sequence': owner})
                    if completion['state'] != 'SUCCEEDED':
                        raise RuntimeError('Batch job ended with ' + completion['state'])
                    refs = []
                    for index in range(stage['settings']['tasks']):
                        result_key = f"jobs/{stage['job']}/task-{index:05d}.json"
                        raw = evidence.get(result_key)
                        decode(raw)  # Reject absent or malformed task results.
                        refs.append(dict(key=result_key, sha256=digest(raw)))
                    proceed = True
                    for condition in stage.get('continue_if', []):
                        observed = objects.get(store, condition['key'])
                        proceed = proceed and all(observed.get(k) == v for k, v in condition['equals'].items())
                    result = dict(job=stage['job'], evidence=program.EVIDENCE, results=refs,
                                  continue_approved=proceed, reserve_usd=stage['reserve_usd'])
                finally:
                    # Preserve results first; clean only the job labelled by this plan.
                    # An uncertain submission is never treated as proven absence.
                    receipt = clean(store, key, stage, owner, completion)
                if plan.get('charge_from_cleanup'):
                    result.update(receipt_charge(receipt, stage))
                objects.save(store, key + '/result.json', result)
            spent += result.get('charged_usd', result['reserve_usd'])
            report.update(spent_usd=spent, active_usd=plan['active_usd'])
            report['completed'].append(result)
            on_checkpoint = getattr(program, 'on_checkpoint', None)
            if on_checkpoint is not None:
                on_checkpoint(store, plan, report)
            if not result['continue_approved'] or stage['review_after']:
                report['outcome'] = 'review'
                break
    except Exception as error:
        report.update(outcome='failure', error=repr(error))
    # One durable handoff per invocation. It does not enqueue a model itself.
    objects.save(store, base + '/handoffs/' + uuid.uuid4().hex + '.json', report)
    return report
