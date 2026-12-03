import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import torch

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, lifecycle, network, trainer
from tools.learning.train import make_batch_spec
from tools.learning.tests.test_data import MemoryStore as DatasetStore

FIXTURE = Path(__file__).resolve().parents[1] / 'fixture'


class MemoryStore(DatasetStore):
    def get(self, name):
        if name not in self:
            raise FileNotFoundError(name)
        return super().get(name)

    def list(self, prefix):
        return sorted(key for key in self if key.startswith(prefix))


def make_dataset(root):
    root.mkdir()
    with tempfile.TemporaryDirectory(dir=root) as temp:
        staging = Path(temp)
        writers = {kind: assets.Shards(staging, kind) for kind in assets.KINDS}
        for p, part in enumerate(assets.PARTS):
            for i in range(7):
                index = p * 10 + i
                writers[part].add(dict(inputs=[[index, 320, 767], [327, 384 + index, 760]],
                                       teacher_cp=(index - 10) * 25, result_to_move=(i % 3) / 2))
        manifest = dict(schema=assets.SCHEMA, parents=[], game=network.GAME, profile=network.PROFILE,
                        encoding=network.ENCODING, engine_revision='a' * 40, shards={k: writer.flush() for k, writer in writers.items()})
        return assets.install(staging, root, manifest)


class TrainingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        dataset = make_dataset(self.root / 'datasets')
        self.config = dict(dataset=dataset, width=8, seed=552, threads=1, batch_size=3, epochs=3,
                           checkpoint_batches=1)

    def test_exact_next_batch_and_checkpoint_retry(self):
        expected = trainer.train(self.root, self.config)
        resumed = self.root / 'resumed'
        shutil.copytree(self.root / 'datasets', resumed / 'datasets')
        store = MemoryStore()
        paused = trainer.train(resumed, self.config, store, stop_at_step=2)
        training_id = paused['training_id']
        self.assertEqual((paused['status'], paused['step']), ('paused', 2))
        self.assertFalse(any(key.startswith('models/') for key in store))
        prefix = f'checkpoints/{training_id}'
        # A partial upload has no published manifest and cannot win resume selection.
        store[f'{prefix}/300/state.pt'] = b'partial'
        fresh = self.root / 'fresh'
        shutil.copytree(self.root / 'datasets', fresh / 'datasets')
        # The next step is at the epoch boundary. Compare the complete state,
        # including optimizer moments, random state, and the next data cursor.
        trainer.train(fresh, self.config, store, resume=True, stop_at_step=3)
        expected_step = lifecycle.read_checkpoint(self.root, training_id, 3)
        resumed_step = lifecycle.read_checkpoint(fresh, training_id, 3, store)
        self.assertStateEqual(expected_step, resumed_step)
        manifest_path = f'{prefix}/3/manifest.json'
        published = store[manifest_path]
        lifecycle.save_checkpoint(fresh, *expected_step, remote=store)
        self.assertEqual(store[manifest_path], published)
        expected_step[1]['model']['bias'][0] += 1
        with self.assertRaisesRegex(ValueError, 'conflicting immutable'):
            lifecycle.save_checkpoint(fresh, *expected_step, remote=store)
        actual = trainer.train(fresh, self.config, store, resume=True)
        self.assertEqual(actual, expected)
        self.assertEqual(trainer.train(fresh, self.config, store, resume=True), expected)
        newest = lifecycle.latest_checkpoint(fresh, training_id, store)
        self.assertEqual(newest, expected['step'])
        manifest = decode(store[f'{prefix}/3/manifest.json'])
        state_name, = manifest['files']
        store[f'{prefix}/3/{state_name}'] = b'corrupt'
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            lifecycle.read_checkpoint(fresh, training_id, 3, store)

    def assertStateEqual(self, left, right):
        if isinstance(left, torch.Tensor):
            self.assertTrue(torch.equal(left, right))
        elif isinstance(left, dict):
            self.assertEqual(left.keys(), right.keys())
            for key, value in left.items():
                self.assertStateEqual(value, right[key])
        elif isinstance(left, (list, tuple)):
            for x, y in zip(left, right, strict=True):
                self.assertStateEqual(x, y)
        else:
            self.assertEqual(left, right)

    def test_validation_selection_precedes_test_read(self):
        original = assets.Dataset.rows
        calls = []

        def tracked(dataset, part):
            if part == 'test':
                checkpoints = self.root / 'checkpoints'
                identity, = checkpoints.iterdir()
                _, state = lifecycle.read_checkpoint(self.root, identity.name, 9)
                self.assertEqual((state['epoch'], state['best_step']), (3, 3))
            calls.append(part)
            return original(dataset, part)

        with patch.object(assets.Dataset, 'rows', tracked), patch.object(
                trainer, '_evaluate', side_effect=[0.1, 0.3, 0.2, 0.4]):
            result = trainer.train(self.root, self.config)
        self.assertEqual(calls, ['train', 'validation', 'test'])
        self.assertEqual((result['checkpoint_step'], result['validation_loss'], result['test_loss']), (3, 0.1, 0.4))
        _, state = lifecycle.read_checkpoint(self.root, result['training_id'], 3)
        model = network.Network(self.config['width'])
        model.load_state_dict(state['model'])
        self.assertEqual(digest(network.export(model)), result['model_id'])

    def test_immutable_generation_and_model_retrieval(self):
        store = MemoryStore()
        baseline = dict(status='baseline', engine_revision='a' * 40, parent_generation=None,
                        candidate_generation=None, model=None, datasets=[], settings={'hash_mb': 16}, match=None)
        parent = lifecycle.save_generation(self.root, baseline, b'frozen engine build', store)
        self.config['parent_generation'] = parent
        result = trainer.train(self.root, self.config, store)
        model = dict(sha256=result['model_id'], export_id=result['export_id'])
        candidate = dict(baseline, status='candidate', parent_generation=parent,
                         model=model, datasets=[self.config['dataset']])
        with self.assertRaisesRegex(ValueError, 'identify their parent'):
            lifecycle.save_generation(self.root, dict(candidate, parent_generation=None), remote=store)
        wrong_baseline = lifecycle.save_generation(self.root, dict(baseline, engine_revision='b' * 40),
                                                   b'other engine build', store)
        with self.assertRaisesRegex(ValueError, 'producing baseline'):
            trainer.train(self.root, dict(self.config, parent_generation=wrong_baseline), store)
        candidate_id = lifecycle.save_generation(self.root, candidate, remote=store)
        promoted = dict(candidate, status='qualified', candidate_generation=candidate_id, match={'wins': 5})
        qualified = lifecycle.save_generation(self.root, promoted, remote=store)
        self.assertEqual(lifecycle.save_generation(self.root, promoted, remote=store), qualified)
        copy = self.root / 'copy'
        self.assertEqual(lifecycle.read_generation(copy, qualified, store), promoted)
        self.assertEqual(lifecycle.read_generation(copy, parent, store), baseline)
        self.assertEqual((copy / 'generations' / parent / 'engine.bin').read_bytes(), b'frozen engine build')
        ancestry, data = lifecycle.read_model_export(copy, model['sha256'], model['export_id'], store)
        self.assertEqual(digest(data), model['sha256'])
        self.assertEqual(ancestry['training']['config']['parent_generation'], parent)
        key = f'models/{model["sha256"]}/model.nnue'
        store[key] = b'corrupt'
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            lifecycle.read_model_export(copy, model['sha256'], model['export_id'], store)

    def test_deferred_test_and_warm_start(self):
        parts = []
        original = assets.Dataset.rows

        def observe(dataset, part):
            parts.append(part)
            return original(dataset, part)

        config = self.config | dict(defer_test=True, topology='residual8')
        with patch.object(assets.Dataset, 'rows', observe):
            fit = trainer.train(self.root, config)
            initial = dict(training_id=fit['training_id'], step=fit['checkpoint_step'])
            child = trainer.train(self.root, config | dict(initialize_from=initial), stop_at_step=1)
        self.assertNotIn('test', parts)
        self.assertNotIn('test_loss', fit)
        self.assertNotEqual(child['training_id'], fit['training_id'])
        spec, state = lifecycle.read_checkpoint(self.root, child['training_id'], 1)
        self.assertEqual(spec['config']['initialize_from'], initial)
        self.assertEqual((state['epoch'], state['offset'], state['step']), (0, 3, 1))
        with self.assertRaisesRegex(ValueError, 'topology'):
            trainer.train(self.root, config | dict(initialize_from=initial, topology='linear'))

    def test_quantized_predictor_matches_wire_and_residual_integer_head(self):
        model = network.Network(8)
        inputs = [[[1, 320, 767], [327, 385, 760]], [[2, 320, 767], [327, 386, 760]]]
        padded = torch.tensor([[side + [768] * (32 - len(side)) for side in row]
                               for row in inputs], dtype=torch.int16)
        self.assertEqual(network.quantized_predictor(model)(padded).tolist(),
                         network.integer_scores(network.export(model), inputs))
        residual = network.ResidualNetwork(8)
        with torch.no_grad():
            for parameter in residual.parameters():
                parameter.zero_()
            residual.hidden.bias[0] = 1.0
            residual.residual.weight[0, 0] = -1.5
        self.assertEqual(network.quantized_predictor(residual)(padded).tolist(), [-2, -2])

    def test_batch_uses_existing_transport_and_a_pinned_manifest(self):
        cloud = dict(project='mshogi-test', region='us-central1', store_uri='gs://mshogi-test/runs/example',
                     service_account='train@mshogi-test.iam.gserviceaccount.com')
        data = encode(self.config)
        manifest = cloud['store_uri'] + '/settings.json'
        spec = make_batch_spec(data, manifest, 'example/train@sha256:' + 'a' * 64, cloud)
        group, = spec['taskGroups']
        self.assertEqual(group['taskCount'], '1')
        container = group['taskSpec']['runnables'][0]['container']
        self.assertEqual(container['commands'][:7], ['-m', 'tools.learning.train', 'worker', '--manifest',
                                                     manifest, '--sha256', digest(data)])

    def test_synthetic_binary_and_known_answer_positions(self):
        data, cases = network.synthetic()
        self.assertEqual(data, (FIXTURE / 'synthetic.nnue').read_bytes())
        self.assertEqual(cases, decode((FIXTURE / 'synthetic-vectors.json').read_bytes()))
        # b2 gives signed half ties. c2 saturates the head. d2 clamps
        # 254-64 to 127; e2 uses the bias to reduce 127 to 63.
        self.assertEqual([vector['score_cp'] for vector in cases['positions']],
                         [1, -1, 20_000, -20_000, 512, 254, 0])
        with self.assertRaisesRegex(ValueError, 'payload length'):
            network.read_model(data + b'\0')
        with self.assertRaisesRegex(ValueError, 'out-of-range'):
            model = network.Network(8)
            with torch.no_grad():
                model.head.weight[0, 0] = float('inf')
            network.export(model)
