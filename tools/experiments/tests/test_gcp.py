"""Transport-contract tests; these are not live GCP execution evidence."""
import concurrent.futures
import json
import subprocess
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools.experiments import gcp


class Missing(Exception): pass
class Conflict(Exception): pass
class Denied(Exception): pass


class Blob:
    def __init__(self, name, objects):
        self.name, self.objects = name, objects
        self.size = None
        self.generation = None
        self.uploads, self.downloads, self.deletes = [], [], []

    def upload_from_string(self, data, **kwargs):
        self.uploads.append(kwargs)
        if self.name in self.objects:
            raise Conflict()
        self.objects[self.name] = (data, 7)

    def reload(self, **kwargs):
        if self.name not in self.objects: raise Missing()
        data, self.generation = self.objects[self.name]
        self.size = len(data)

    def download_as_bytes(self, **kwargs):
        self.downloads.append(kwargs)
        data, generation = self.objects[self.name]
        if kwargs['if_generation_match'] != generation: raise Conflict()
        return data

    def delete(self, **kwargs):
        self.deletes.append(kwargs)
        if kwargs['if_generation_match'] != self.objects[self.name][1]: raise Conflict()
        del self.objects[self.name]

    def exists(self, **kwargs): return self.name in self.objects


class Bucket:
    def __init__(self): self.objects, self.blobs = {}, {}
    def blob(self, name):
        return self.blobs.setdefault(name, Blob(name, self.objects))


class Client:
    def __init__(self): self.b = Bucket()
    def bucket(self, name): return self.b
    def list_blobs(self, bucket, prefix, **kwargs):
        return [SimpleNamespace(name=k) for k in bucket.objects if k.startswith(prefix)]


WORKER = ['-m', 'tools.strength.worker', '--manifest', 'gs://test-bucket/m.json']


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.errors = patch.object(gcp, '_api_errors', return_value=(Missing, Conflict))
        self.errors.start()
        self.addCleanup(self.errors.stop)
        self.client = Client()
        self.store = gcp.GCSStore('gs://test-bucket/study', client=self.client, max_object_bytes=32)

    def test_create_only_winner_is_unchanged(self):
        self.assertTrue(self.store.put('job/success', b'first'))
        self.assertFalse(self.store.put('job/success', b'conflicting retry'))
        self.assertEqual(self.store.get('job/success'), b'first')
        blob = self.client.b.blob('study/job/success')
        self.assertTrue(all(x['if_generation_match'] == 0 for x in blob.uploads))
        self.assertEqual(blob.downloads[-1]['if_generation_match'], 7)
        self.assertEqual(blob.downloads[-1]['checksum'], 'crc32c')

    def test_missing_and_denied_are_distinct(self):
        with self.assertRaises(FileNotFoundError): self.store.get('missing')
        blob = self.client.b.blob('study/denied')
        blob.reload = Mock(side_effect=Denied())
        with self.assertRaises(Denied): self.store.get('denied')
        blob.exists = Mock(side_effect=Denied())
        with self.assertRaises(Denied): self.store.exists('denied')
        blob.upload_from_string = Mock(side_effect=Denied())
        with self.assertRaises(Denied): self.store.put('denied', b'x')

    def test_claim_delete_checks_content_and_generation(self):
        self.store.put('claims/job', b'owner-one')
        with self.assertRaisesRegex(ValueError, 'owner mismatch'):
            self.store.delete('claims/job', b'owner-two')
        self.assertEqual(self.store.get('claims/job'), b'owner-one')
        self.assertTrue(self.store.delete('claims/job', b'owner-one'))
        self.assertEqual(self.client.b.blob('study/claims/job').deletes[-1]['if_generation_match'], 7)
        self.assertFalse(self.store.delete('claims/job', b'owner-one'))

    def test_generation_race_cannot_remove_replacement_claim(self):
        self.store.put('claims/job', b'owner-one')
        blob = self.client.b.blob('study/claims/job')
        original = blob.download_as_bytes
        def race(**kw):
            data = original(**kw)
            self.client.b.objects[blob.name] = (b'owner-two', 8)
            return data
        blob.download_as_bytes = race
        with self.assertRaises(Conflict): self.store.delete('claims/job', b'owner-one')
        self.assertEqual(self.client.b.objects[blob.name], (b'owner-two', 8))

    def test_list_is_scoped_to_root(self):
        self.store.put('a/result', b'a')
        self.store.put('b/result', b'b')
        self.client.b.objects['study2/secret'] = (b'x', 1)
        self.assertEqual(self.store.list(), ['a/result', 'b/result'])
        self.assertEqual(self.store.list('a/'), ['a/result'])

    def test_unsafe_keys_and_large_objects_rejected(self):
        for key in ['../x', '/x', 'x//y', 'x/../y', 'x\\y', 'x\ny', '']:
            with self.subTest(key=key), self.assertRaises(ValueError): self.store.put(key, b'x')
        with self.assertRaises(ValueError): self.store.list('/')
        with self.assertRaises(ValueError): self.store.put('large', b'x' * 33)
        self.client.b.objects['study/large'] = (b'x' * 33, 1)
        with self.assertRaises(ValueError): self.store.get('large')
        for uri in ['https://bucket/a', 'gs://test-bucket/a?x=1', 'gs://test-bucket/../a', 'gs://test-bucket//a', 'gs://test-bucket/%2e']:
            with self.subTest(uri=uri), self.assertRaises(ValueError): gcp.parse_uri(uri)


CONFIG = {'project': 'test-project', 'region': 'us-central1',
          'store_uri': 'gs://test-results/experiment',
          'service_account': 'worker@test-project.iam.gserviceaccount.com'}
IMAGE = 'us-central1-docker.pkg.dev/test-project/runner/worker@sha256:' + 'a' * 64
MANIFEST = 'gs://test-results/experiment/manifest.json'


class BatchTests(unittest.TestCase):
    def test_eight_workers_one_task_per_whole_machine(self):
        cfg = gcp.batch_config(MANIFEST, IMAGE, CONFIG, 100, WORKER)
        group = cfg['taskGroups'][0]
        self.assertEqual((group['taskCount'], group['parallelism'], group['taskCountPerNode']), ('100', '8', '1'))
        self.assertEqual(group['taskSpec']['computeResource']['cpuMilli'], '4000')
        self.assertEqual(group['taskSpec']['maxRunDuration'], '21600s')
        self.assertEqual(group['taskSpec']['maxRetryCount'], 1)
        policy = cfg['allocationPolicy']
        self.assertEqual(policy['instances'][0]['policy']['provisioningModel'], 'STANDARD')
        self.assertEqual(policy['instances'][0]['policy']['machineType'], 'c3-standard-4')
        self.assertEqual(policy['location']['allowedLocations'], ['regions/us-central1'])
        container = group['taskSpec']['runnables'][0]['container']
        self.assertEqual(container['entrypoint'], 'python3')
        self.assertEqual(container['commands'], WORKER)
        self.assertNotIn('script', group['taskSpec']['runnables'][0])

    def test_explicit_network_is_emitted_without_default_network(self):
        config = {**CONFIG, 'network':'projects/test-project/global/networks/experiment-workers',
                  'subnetwork':'projects/test-project/regions/us-central1/subnetworks/experiment-workers'}
        result = gcp.batch_config(MANIFEST, IMAGE, config, 1, WORKER)
        self.assertEqual(result['allocationPolicy']['network']['networkInterfaces'],
                         [{'network':config['network'], 'subnetwork':config['subnetwork']}])
        self.assertNotIn('network', gcp.batch_config(MANIFEST, IMAGE, CONFIG, 1, WORKER)['allocationPolicy'])

    def test_network_names_project_region_and_pair_are_validated(self):
        network = 'projects/test-project/global/networks/experiment-workers'
        subnet = 'projects/test-project/regions/us-central1/subnetworks/experiment-workers'
        invalid = [
            {'network': network}, {'subnetwork': subnet},
            {'network': network.replace('test-project','other-project'), 'subnetwork': subnet},
            {'network': network, 'subnetwork': subnet.replace('test-project','other-project')},
            {'network': network, 'subnetwork': subnet.replace('us-central1','us-east1')},
            {'network': network, 'subnetwork': subnet + '/'},
            {'network': network + '/../../other', 'subnetwork': subnet},
            {'network': 'global/networks/experiment-workers', 'subnetwork': subnet},
            {'network': network.rsplit('/',1)[0] + '/Bad_name', 'subnetwork': subnet},
            {'network': None, 'subnetwork': None},
        ]
        for values in invalid:
            with self.subTest(values=values), self.assertRaises(ValueError):
                gcp.validate_config({**CONFIG, **values})

    def test_small_pilot_and_sixteen_ceiling(self):
        self.assertEqual(gcp.batch_config(MANIFEST, IMAGE, CONFIG, 1, WORKER)['taskGroups'][0]['parallelism'], '1')
        self.assertEqual(gcp.batch_config(MANIFEST, IMAGE, {**CONFIG, 'parallelism':16}, 100, WORKER)['taskGroups'][0]['parallelism'], '16')
        for key, value in [('parallelism',17), ('parallelism',True), ('cpu_milli',1000), ('machine_type','e2-standard-4'), ('max_retries',10), ('max_run_seconds',0), ('unexpected',1), ('vm_hourly_usd',float('nan'))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                gcp.batch_config(MANIFEST, IMAGE, {**CONFIG, key:value}, 1, WORKER)
        with self.assertRaises(ValueError): gcp.batch_config(MANIFEST, IMAGE.split('@')[0]+':latest', CONFIG, 1, WORKER)
        with self.assertRaises(ValueError): gcp.batch_config(MANIFEST, IMAGE, CONFIG, 0, WORKER)
        with self.assertRaises(ValueError): gcp.batch_config(MANIFEST, IMAGE, CONFIG, 1, [])


TOPIC = 'projects/test-project/topics/experiment-completion'
NOTICE_CONFIG = {**CONFIG, 'notification_topic': TOPIC}
JOB_NAME = 'projects/test-project/locations/us-central1/jobs/pilot-01'


def observed(state):
    return {'name': JOB_NAME, 'uid': 'unique-job-generation', 'status': {'state': state},
            'notifications': [{'pubsubTopic': TOPIC, 'message': {'type': 'JOB_STATE_CHANGED'}}]}


class Message:
    def __init__(self, **overrides):
        self.attributes = {'Type': 'JOB_STATE_CHANGED', 'JobUID': 'unique-job-generation',
                           'JobName': JOB_NAME, 'NewJobState': 'SUCCEEDED', **overrides}
        self.acks, self.nacks = 0, 0
    def ack(self): self.acks += 1
    def nack(self): self.nacks += 1


class Subscriber:
    def __init__(self, messages=(), error=None, topic=TOPIC, existing=False):
        self.messages, self.error, self.topic, self.existing = messages, error, topic, existing
        self.stream = concurrent.futures.Future()
        self.subscription = None
        self.deleted = []
    def create_subscription(self, request, timeout):
        if self.existing:
            raise RuntimeError('already exists')
        self.subscription, self.request = request['name'], request
    def delete_subscription(self, request, timeout):
        self.deleted.append(request['subscription'])
    def get_subscription(self, request, timeout):
        self.subscription = request['subscription']
        return SimpleNamespace(topic=self.topic, detached=False)
    def subscribe(self, name, callback):
        if self.error:
            self.stream.set_exception(self.error)
        for message in self.messages:
            callback(message)
        return self.stream


class NotificationTests(unittest.TestCase):
    def test_optional_topic_sets_official_batch_notification(self):
        cfg = gcp.batch_config(MANIFEST, IMAGE, NOTICE_CONFIG, 1, WORKER)
        self.assertEqual(cfg['notifications'], [{'pubsubTopic': TOPIC, 'message': {'type': 'JOB_STATE_CHANGED'}}])
        self.assertNotIn('notifications', gcp.batch_config(MANIFEST, IMAGE, CONFIG, 1, WORKER))
        with self.assertRaises(ValueError):
            gcp.validate_config({**CONFIG, 'notification_topic': 'projects/other-project/topics/events'})

    def test_initial_completed_requires_no_stream(self):
        client = Mock()
        with patch.object(gcp, 'status_job', return_value=observed('SUCCEEDED')) as status:
            result = gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
        self.assertEqual(result['completion_source'], 'initial-status')
        self.assertEqual(status.call_count, 1)
        client.subscribe.assert_not_called()

    def test_initial_failed_retains_authoritative_receipt(self):
        with patch.object(gcp, 'status_job', return_value=observed('FAILED')):
            with self.assertRaises(gcp.BatchJobFailed) as raised:
                gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, Mock())
        self.assertEqual(raised.exception.result['job']['status']['state'], 'FAILED')

    def test_initial_cancellation_or_deletion_never_waits_or_succeeds(self):
        for state in ('CANCELLED', 'DELETION_IN_PROGRESS', 'CANCELLATION_IN_PROGRESS'):
            with self.subTest(state=state), patch.object(gcp, 'status_job', return_value=observed(state)):
                client = Mock()
                with self.assertRaises(gcp.BatchJobFailed) as raised:
                    gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
                self.assertEqual(raised.exception.result['job']['status']['state'], state)
                client.subscribe.assert_not_called()
                if state.endswith('_IN_PROGRESS'):
                    self.assertFalse(raised.exception.result['cleanup_complete'])
                    self.assertTrue(raised.exception.result['requires_cleanup_verification'])

    def test_cancellation_or_deletion_event_retains_unsuccessful_receipt(self):
        for state in ('CANCELLED', 'DELETION_IN_PROGRESS', 'CANCELLATION_IN_PROGRESS'):
            with self.subTest(state=state):
                client = Subscriber([Message(NewJobState=state)])
                with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING'), observed('RUNNING'), observed(state)]):
                    with self.assertRaises(gcp.BatchJobFailed) as raised:
                        gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
                self.assertEqual(raised.exception.result['notification']['NewJobState'], state)
                self.assertTrue(client.stream.cancelled())

    def test_filters_other_uid_name_and_nonterminal_then_verifies_success(self):
        messages = [Message(JobUID='old-generation'), Message(JobName='different-job'),
                    Message(NewJobState='RUNNING'), Message(Type='TASK_STATE_CHANGED'), Message()]
        client = Subscriber(messages)
        with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING'), observed('RUNNING'), observed('SUCCEEDED')]) as status:
            result = gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
        self.assertEqual(status.call_count, 3)
        self.assertEqual(result['completion_source'], 'pubsub-terminal-event')
        self.assertTrue(all(m.acks == 1 for m in messages))
        self.assertTrue(client.stream.cancelled())

    def test_numeric_project_notification_matches_id_describe(self):
        event = Message(JobName='projects/216675633801/locations/us-central1/jobs/pilot-01', Region='us-central1')
        with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING'), observed('RUNNING'), observed('SUCCEEDED')]) as status:
            result = gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, Subscriber([event]))
        self.assertEqual(status.call_count, 3)
        self.assertEqual(event.acks, 1)
        self.assertEqual(result['notification']['JobName'], event.attributes['JobName'])
        self.assertEqual(result['job']['name'], JOB_NAME)

    def test_describe_alias_can_change_without_changing_uid(self):
        initial = observed('RUNNING')
        initial['name'] = 'projects/216675633801/locations/us-central1/jobs/pilot-01'
        with patch.object(gcp, 'status_job', side_effect=[initial, observed('RUNNING'), observed('SUCCEEDED')]):
            result = gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, Subscriber([Message()]))
        self.assertEqual(result['job']['status']['state'], 'SUCCEEDED')

    def test_numeric_alias_still_rejects_wrong_uid_job_region_and_path(self):
        numeric = 'projects/216675633801/locations/us-central1/jobs/pilot-01'
        messages = [Message(JobName=numeric, JobUID='other-uid'),
                    Message(JobName=numeric.replace('pilot-01', 'other-job')),
                    Message(JobName=numeric.replace('us-central1', 'us-east1')),
                    Message(JobName=numeric, Region='us-east1'),
                    Message(JobName=numeric.replace('projects/216675633801', 'projects/other-project')),
                    Message(JobName='prefix/' + numeric),
                    Message(JobName=numeric + '/extra'),
                    Message(JobName=numeric)]
        with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING'), observed('RUNNING'), observed('SUCCEEDED')]) as status:
            result = gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, Subscriber(messages))
        self.assertEqual(status.call_count, 3)
        self.assertTrue(all(event.acks == 1 for event in messages))
        self.assertEqual(result['notification']['JobName'], numeric)

    def test_event_alias_never_bypasses_authoritative_refetch_identity(self):
        numeric = 'projects/216675633801/locations/us-central1/jobs/pilot-01'
        for field, value in [('uid','replacement-uid'), ('name',numeric.replace('pilot-01','other-job')),
                             ('name',numeric.replace('us-central1','us-east1'))]:
            with self.subTest(field=field, value=value):
                final = observed('SUCCEEDED'); final[field] = value
                message = Message(JobName=numeric)
                with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING'), observed('RUNNING'), final]):
                    with self.assertRaisesRegex(ValueError, 'identity changed'):
                        gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, Subscriber([message]))
                self.assertEqual(message.acks, 0)
                self.assertEqual(message.nacks, 1)

    def test_failure_event_is_not_success_and_keeps_notification(self):
        client = Subscriber([Message(NewJobState='FAILED')])
        with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING'), observed('RUNNING'), observed('FAILED')]):
            with self.assertRaises(gcp.BatchJobFailed) as raised:
                gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
        self.assertEqual(raised.exception.result['notification']['NewJobState'], 'FAILED')
        self.assertTrue(client.stream.cancelled())

    def test_event_is_retained_until_authoritative_state_is_terminal(self):
        first, redelivery = Message(), Message()
        client = Subscriber([first, redelivery])
        with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING'), observed('RUNNING'), observed('RUNNING'), observed('SUCCEEDED')]) as status:
            result = gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
        self.assertEqual(first.nacks, 1)
        self.assertEqual(redelivery.acks, 1)
        self.assertEqual(status.call_count, 4)
        self.assertEqual(result['job']['status']['state'], 'SUCCEEDED')

    def test_stream_failure_exits_instead_of_hanging(self):
        client = Subscriber(error=Denied('subscriber denied'))
        with patch.object(gcp, 'status_job', return_value=observed('RUNNING')):
            with self.assertRaises(Denied):
                gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)

    def test_existing_subscription_on_wrong_topic_rejected_and_reused_on_right_topic(self):
        client = Subscriber(topic='projects/test-project/topics/other-topic', existing=True)
        with patch.object(gcp, 'status_job', return_value=observed('RUNNING')):
            with self.assertRaisesRegex(ValueError, 'different topic'):
                gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
        self.assertEqual(client.deleted, [])
        client = Subscriber([Message()], existing=True)
        with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING')] * 2 + [observed('SUCCEEDED')]):
            gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
        self.assertEqual(client.deleted, [client.subscription])

    def test_private_subscription_filters_on_uid_and_is_deleted(self):
        client = Subscriber([Message()])
        with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING')] * 2 + [observed('SUCCEEDED')]):
            gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
        self.assertEqual(client.request['filter'], 'attributes.JobUID = "unique-job-generation"')
        self.assertEqual(client.request['topic'], TOPIC)
        self.assertIn('pilot-01', client.subscription)
        self.assertEqual(client.deleted, [client.subscription])

    def test_job_that_ends_before_subscription_exists_is_found_by_second_lookup(self):
        client = Subscriber()
        with patch.object(gcp, 'status_job', side_effect=[observed('RUNNING'), observed('SUCCEEDED')]):
            result = gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, client)
        self.assertEqual(result['completion_source'], 'initial-status')
        self.assertEqual(client.deleted, [client.subscription])

    def test_concurrent_controllers_each_finish_on_their_own_event(self):
        # One topic and one filtered subscription per controller, as Pub/Sub delivers.
        subs = {}
        class Client(Subscriber):
            def create_subscription(self, request, timeout):
                super().create_subscription(request, timeout)
                self.flt = request['filter']
            def subscribe(self, name, callback):
                subs[name] = (self.flt, callback)
                return self.stream
        def publish(message):
            for flt, callback in list(subs.values()):
                if flt == 'attributes.JobUID = "' + message.attributes['JobUID'] + '"':
                    callback(message)
        jobs = {'job-a': 'uid-a', 'job-b': 'uid-b'}
        finished = []
        def state(job_id, project, region):
            value = observed('SUCCEEDED' if finished else 'RUNNING')
            value['name'] = JOB_NAME.replace('pilot-01', job_id)
            value['uid'] = jobs[job_id]
            return value
        results, errors = {}, []
        def run(job_id):
            try:
                results[job_id] = gcp.wait_for_completion(job_id, NOTICE_CONFIG, Client())
            except Exception as exc:
                errors.append(exc)
        with patch.object(gcp, 'status_job', side_effect=state):
            threads = [threading.Thread(target=run, args=(job,)) for job in jobs]
            for thread in threads:
                thread.start()
            deadline = time.time() + 20
            while len(subs) < 2 and time.time() < deadline:
                time.sleep(.01)
            finished.append(True)
            messages = {job: Message(JobUID=uid, JobName=JOB_NAME.replace('pilot-01', job))
                        for job, uid in jobs.items()}
            publish(messages['job-b'])
            publish(messages['job-a'])
            for thread in threads:
                thread.join(20)
        self.assertEqual(errors, [])
        self.assertEqual(set(results), set(jobs))
        self.assertTrue(all(m.acks == 1 and m.nacks == 0 for m in messages.values()))


    def test_existing_job_without_notifications_rejected(self):
        value = observed('RUNNING'); value['notifications'] = []
        with patch.object(gcp, 'status_job', return_value=value):
            with self.assertRaisesRegex(ValueError, 'does not publish'):
                gcp.wait_for_completion('pilot-01', NOTICE_CONFIG, Mock())


if __name__ == '__main__': unittest.main()
