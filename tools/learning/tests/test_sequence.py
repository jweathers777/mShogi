"""Approved sequence boundaries, durable recovery and automatic callback routing."""
import copy
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.experiments.core import decode, encode
from tools.learning.campaign import jobs, objects, sequence


class Store(dict):
    def get(self, key):
        if key not in self:
            raise FileNotFoundError(key)
        return self[key]

    def exists(self, key):
        return key in self

    def put(self, key, value):
        if key in self:
            return False
        self[key] = value
        return True

    def delete(self, key, expected):
        if self[key] != expected:
            raise ValueError('claim changed')
        del self[key]


class SequenceTests(unittest.TestCase):
    def setUp(self):
        self.store, self.evidence = Store(), Store()
        self.program = SimpleNamespace(STORE='gs://bucket/store', EVIDENCE='gs://bucket/evidence',
            APPROVAL='approved', OPERATIONS={'test': None}, __spec__=SimpleNamespace(name='example'))
        cloud = dict(project='mshogi', region='us-central1', service_account='x@mshogi.iam.gserviceaccount.com',
                     max_run_seconds=60, max_retries=0, vm_hourly_usd=1)
        self.plan = dict(name='example-run', task='MSH-309', branch='codex/example', approval='approved',
            cap_usd=10, spent_usd=0, active_usd=0, stages=[
                dict(job='stage-one', settings=dict(operation='test', image='repo/img@sha256:' + 'a'*64, tasks=1),
                     cloud=cloud, reserve_usd=1, review_after=False),
                dict(job='stage-two', settings=dict(operation='test', image='repo/img@sha256:' + 'a'*64, tasks=1),
                     cloud=cloud, reserve_usd=1, review_after=False)])
        self.submissions, self.cleanups = [], []
        self.addCleanup(patch.stopall)
        patch.object(sequence.gcp, 'GCSStore', side_effect=lambda uri:
                     self.store if uri == self.program.STORE else self.evidence).start()
        patch.object(sequence.jobs, 'submit', side_effect=self.submit).start()
        patch.object(sequence, 'clean', side_effect=self.clean).start()

    def submit(self, program, name, cfg, cloud, **kw):
        if self.store.exists(f'jobs/{name}/completion.json'):
            return objects.get(self.store, f'jobs/{name}/completion.json')
        self.submissions.append(name)
        self.evidence.put(f'jobs/{name}/task-00000.json', encode(dict(valid=True)))
        receipt = dict(state='SUCCEEDED', uid=name)
        objects.save(self.store, f'jobs/{name}/completion.json', receipt)
        return receipt

    def clean(self, store, key, stage, owner, completion):
        self.cleanups.append(stage['job'])
        return dict(verified_absent=True)

    def test_routine_transition_and_replay_do_not_repeat_work(self):
        result = sequence.run(self.program, self.plan)
        self.assertEqual(result['outcome'], 'complete')
        self.assertEqual(result['spent_usd'], 2)
        self.assertEqual(self.submissions, ['stage-one', 'stage-two'])
        self.assertEqual(len(result['completed']), 2)
        sequence.run(self.program, self.plan)
        self.assertEqual(self.submissions, ['stage-one', 'stage-two'])

    def test_budget_counts_prior_spend_active_and_next_reservation(self):
        self.plan.update(cap_usd=3, spent_usd=1, active_usd=1)
        result = sequence.run(self.program, self.plan)
        self.assertEqual(result['outcome'], 'budget')
        self.assertEqual(self.submissions, ['stage-one'])
        self.assertEqual(result['next_job'], 'stage-two')

    def test_verified_cost_is_charged_before_the_next_stage(self):
        self.plan.update(cap_usd=1.5, charge_from_cleanup=True)
        receipt = dict(verified_absent=True, remaining_vms=[], remaining_jobs=[], remaining_disks=[],
                       at_epoch=1800, owned_job={'createTime': '1970-01-01T00:00:00Z'})
        with patch.object(sequence, 'clean', return_value=receipt):
            result = sequence.run(self.program, self.plan)
        self.assertEqual(result['outcome'], 'complete')
        self.assertEqual(result['spent_usd'], 1)
        self.assertEqual(result['completed'][0]['charged_usd'], 0.5)

    def test_review_and_failed_continuation_condition_stop(self):
        objects.save(self.store, 'decision.json', dict(outcome='stop'))
        self.plan['stages'][0]['continue_if'] = [dict(key='decision.json', equals=dict(outcome='pass'))]
        self.assertEqual(sequence.run(self.program, self.plan)['outcome'], 'review')
        self.assertEqual(self.submissions, ['stage-one'])

    def test_recovered_absence_without_creation_time_charges_full_reservation(self):
        self.plan.update(cap_usd=1.5, charge_from_cleanup=True)
        receipt = dict(verified_absent=True, remaining_vms=[], remaining_jobs=[], remaining_disks=[])
        with patch.object(sequence, 'clean', return_value=receipt):
            result = sequence.run(self.program, self.plan)
        self.assertEqual(result['outcome'], 'budget')
        self.assertEqual(result['spent_usd'], 1)
        self.assertIsNone(result['completed'][0]['vm_hours_upper'])
        self.assertEqual(self.submissions, ['stage-one'])

    def test_missing_result_cleans_and_retains_failure(self):
        with patch.object(sequence.jobs, 'submit', return_value=dict(state='FAILED')):
            result = sequence.run(self.program, self.plan)
        self.assertEqual(result['outcome'], 'failure')
        self.assertEqual(self.cleanups, ['stage-one'])
        self.assertEqual(result['active_usd'], 1)
        self.assertTrue(any('/handoffs/' in key for key in self.store))

    def test_interruption_after_terminal_record_reattaches_without_submit(self):
        self.submit(self.program, 'stage-one', {}, {})
        self.submissions.clear()
        result = sequence.run(self.program, self.plan)
        self.assertEqual(result['outcome'], 'complete')
        self.assertEqual(self.submissions, ['stage-two'])

    def test_concurrent_or_crashed_controller_needs_reconciliation(self):
        self.store.put('sequences/example-run/controller.json', b'old owner')
        with self.assertRaisesRegex(RuntimeError, 'already claimed'):
            sequence.run(self.program, self.plan)
        self.assertEqual(self.submissions, [])

    def test_plan_cannot_change_after_start(self):
        sequence.run(self.program, self.plan)
        changed = copy.deepcopy(self.plan)
        changed['cap_usd'] = 20
        with self.assertRaisesRegex(ValueError, 'conflicting immutable'):
            sequence.run(self.program, changed)

    def test_bad_costs_and_unknown_approval_cannot_dispatch(self):
        for field, value in [('cap_usd', float('nan')), ('approval', 'unapproved')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                sequence.run(self.program, dict(self.plan, **{field: value}))
        self.assertEqual(self.submissions, [])


class LaunchTests(unittest.TestCase):
    def test_completed_job_cannot_be_reused_with_different_settings(self):
        store = Store()
        program = SimpleNamespace(STORE='gs://bucket/store', EVIDENCE='gs://bucket/evidence',
                                  APPROVAL='yes', __spec__=SimpleNamespace(name='example'))
        cloud = dict(project='mshogi', region='us-central1', service_account='x@mshogi.iam.gserviceaccount.com')
        values = dict(image='repo/img@sha256:' + 'a'*64, tasks=1)
        objects.save(store, 'jobs/test-job/completion.json', dict(state='SUCCEEDED'))
        with patch.object(jobs.gcp, 'GCSStore', return_value=store), patch.object(jobs.subprocess, 'run') as command:
            jobs.submit(program, 'test-job', values, cloud)
            with self.assertRaisesRegex(ValueError, 'conflicting immutable'):
                jobs.submit(program, 'test-job', dict(values, tasks=2), cloud)
        command.assert_not_called()

    def test_normal_submit_arms_callback_before_any_cloud_call(self):
        program = SimpleNamespace(STORE='gs://bucket/campaign', __spec__=SimpleNamespace(name='test.campaign'))
        with patch.dict(os.environ, {'CODEX_THREAD_ID': 'owner'}, clear=True), \
                patch.object(Path, 'home', return_value=Path.cwd()), \
                patch.object(Path, 'is_file', return_value=True), \
                patch.object(jobs.subprocess, 'run') as command, patch.object(jobs, 'submit') as submit:
            jobs.main(program, ['submit', '--job', 'test-job', '--settings', 'unused', '--cloud', 'unused'])
        submit.assert_not_called()
        argv = command.call_args.args[0]
        self.assertEqual(argv[argv.index('--thread') + 1], 'owner')
        self.assertEqual(argv.count('launch'), 1)
        self.assertIn('gs://bucket/campaign/jobs/test-job', argv)

    def test_submit_intent_prevents_repeated_paid_dispatch(self):
        store = Store()
        cloud = dict(project='mshogi', region='us-central1', service_account='x@mshogi.iam.gserviceaccount.com')
        program = SimpleNamespace(STORE='gs://bucket/store', EVIDENCE='gs://bucket/evidence',
                                  APPROVAL='yes', __spec__=SimpleNamespace(name='example'))
        values = dict(image='repo/img@sha256:' + 'a'*64, tasks=1)
        with patch.object(jobs.gcp, 'GCSStore', return_value=store), \
                patch.object(jobs.subprocess, 'run') as submit, \
                patch.object(jobs.gcp, 'status_job', side_effect=RuntimeError('lost response')):
            for attempt in range(2):
                with self.assertRaisesRegex(RuntimeError, 'lost response'):
                    jobs.submit(program, 'test-job', values, cloud)
        self.assertEqual(submit.call_count, 1)


if __name__ == '__main__':
    unittest.main()
