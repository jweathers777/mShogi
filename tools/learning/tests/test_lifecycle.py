"""Model exports and generation records, and the synthetic format-2 fixture."""
import tempfile
import unittest
from pathlib import Path

from tools.experiments.core import decode, digest
from tools.learning import chess_template, lifecycle, template
from tools.learning.tests.test_data import MemoryStore as DatasetStore

FIXTURE = Path(__file__).resolve().parents[1] / 'fixture'


class MemoryStore(DatasetStore):
    def get(self, name):
        if name not in self:
            raise FileNotFoundError(name)
        return super().get(name)

    def exists(self, name):
        return name in self

    def list(self, prefix):
        return sorted(key for key in self if key.startswith(prefix))


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_immutable_generation_and_model_retrieval(self):
        store = MemoryStore()
        baseline = dict(status='baseline', engine_revision='a' * 40, parent_generation=None,
                        candidate_generation=None, model=None, datasets=[], settings={'hash_mb': 16},
                        match=None)
        parent = lifecycle.save_generation(self.root, baseline, b'frozen engine build', store)
        data, _ = chess_template.synthetic()
        dataset = 'd' * 64
        training = dict(config=dict(parent_generation=parent), datasets=[dataset])
        model_id, export_id = lifecycle.save_model(self.root, data, training, dict(epoch=3), store)
        self.assertEqual(model_id, digest(data))
        model = dict(sha256=model_id, export_id=export_id)
        candidate = dict(baseline, status='candidate', parent_generation=parent, model=model,
                         datasets=[dataset])
        with self.assertRaisesRegex(ValueError, 'identify their parent'):
            lifecycle.save_generation(self.root, dict(candidate, parent_generation=None), remote=store)
        with self.assertRaisesRegex(ValueError, 'ancestry differs'):
            lifecycle.save_generation(self.root, dict(candidate, datasets=[]), remote=store)
        candidate_id = lifecycle.save_generation(self.root, candidate, remote=store)
        promoted = dict(candidate, status='qualified', candidate_generation=candidate_id, match={'wins': 5})
        qualified = lifecycle.save_generation(self.root, promoted, remote=store)
        self.assertEqual(lifecycle.save_generation(self.root, promoted, remote=store), qualified)
        copy = self.root / 'copy'
        self.assertEqual(lifecycle.read_generation(copy, qualified, store), promoted)
        self.assertEqual(lifecycle.read_generation(copy, parent, store), baseline)
        self.assertEqual((copy / 'generations' / parent / 'engine.bin').read_bytes(), b'frozen engine build')
        ancestry, read = lifecycle.read_model_export(copy, model_id, export_id, store)
        self.assertEqual(read, data)
        self.assertEqual(ancestry['training']['config']['parent_generation'], parent)
        manifest = decode(store[f'models/{model_id}/manifest.json'])
        self.assertEqual((manifest['metadata']['format'], manifest['metadata']['feature_map']),
                         (template.VERSION, chess_template.KING_MIRROR_4))
        store[f'models/{model_id}/model.nnue'] = b'corrupt'
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            lifecycle.read_model_export(copy, model_id, export_id, store)

    def test_rejects_a_model_that_is_not_format_two(self):
        with self.assertRaisesRegex(ValueError, 'model'):
            lifecycle.save_model(self.root, b'MSHNNUE\0' + bytes(64), {}, {}, MemoryStore())

    def test_synthetic_binary_and_known_answer_positions(self):
        data, cases = chess_template.synthetic()
        self.assertEqual(data, (FIXTURE / 'synthetic.nnue').read_bytes())
        self.assertEqual(cases, decode((FIXTURE / 'synthetic-vectors.json').read_bytes()))
        # The fixture exercises several output buckets.
        self.assertGreaterEqual(len({v['output_bucket'] for v in cases['positions']}), 4)
        with self.assertRaisesRegex(ValueError, 'payload length'):
            template.decode(data + b'\0')


if __name__ == '__main__':
    unittest.main()
