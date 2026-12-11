"""Shard trainer: function-preserving start and an end-to-end fit."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.learning import chess_template as ct, fit, template

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'tools/learning/fixture'


class FitTests(unittest.TestCase):
    def test_wider_bucketed_start_from_f1_keeps_its_exact_scores(self):
        vectors = json.loads((FIXTURE / 'f1-vectors.json').read_text())
        f1 = (ROOT / f'desktop/src-tauri/models/{vectors["model_sha256"]}.nnue').read_bytes()
        model = ct.make(128, ct.PIECE_SQUARE, output_buckets=8, bypass=True)
        fit.initialize(model, f1)
        model.constrain()
        data = template.export(model)
        cases = [ct.encode_fen(case['fen'], ct.PIECE_SQUARE, 8) for case in vectors['positions']]
        self.assertEqual(template.integer_scores(data, [(m, o, b) for (m, o), b in cases]),
                         [case['score_cp'] for case in vectors['positions']])

    def test_fit_exports_each_epoch_and_refuses_to_overwrite(self):
        config = dict(shards=[str(FIXTURE / 'selfplay.shard')], width=16, epochs=2, batch_size=64,
                      validation_modulus=4, feature_map=ct.KING_MIRROR_4, activation='screlu',
                      output_buckets=8, bypass=True)
        with tempfile.TemporaryDirectory() as out:
            report = fit.fit(config, out)
            self.assertEqual([h['epoch'] for h in report['history']], [0, 1, 2])
            self.assertEqual(report['spec']['train'] + report['spec']['validation'],
                             report['data']['positions'])
            shape, _, feature_map, _ = template.decode((Path(out) / report['selected']['model']).read_bytes())
            self.assertEqual((shape['width'], feature_map), (16, ct.KING_MIRROR_4))
            with self.assertRaisesRegex(ValueError, 'resume'):
                fit.fit(config, out)
            moved = Path(out) / 'same-inputs.bin'
            moved.write_bytes(Path(config['shards'][0]).read_bytes())
            relocated = dict(config, shards=[str(moved)])
            self.assertEqual(fit.fit(relocated, out, resume=True)['history'], report['history'])
            with self.assertRaisesRegex(ValueError, 'another configuration'):
                fit.fit(dict(relocated, learning_rate=.002), out, resume=True)
        with self.assertRaisesRegex(ValueError, 'unknown'):
            fit.configuration(dict(config, depth=3))
        with self.assertRaisesRegex(ValueError, 'optimizer'):
            fit.configuration(dict(config, final_learning_rate=0))

    def test_initialization_refuses_starts_that_change_the_scores(self):
        f1 = next((ROOT / 'desktop/src-tauri/models').glob('*.nnue')).read_bytes()
        for target in (ct.make(128, ct.KING_MIRROR_4), ct.make(32)):
            with self.assertRaises(ValueError):
                fit.initialize(target, f1)
        bypassed = template.export(ct.make(16, output_buckets=2, bypass=True))
        with self.assertRaisesRegex(ValueError, 'larger'):
            fit.initialize(ct.make(16, output_buckets=2), bypassed)

    def test_validation_games_are_spread_and_never_repeat_in_training(self):
        import numpy as np
        from tools.learning import shards
        held = fit.held_out(np.arange(64 * 1000), 64)
        self.assertTrue(600 < held.sum() < 1400)
        self.assertGreater(len(set((np.flatnonzero(held) % 12).tolist())), 6)
        _, records = shards.read(FIXTURE / 'selfplay.shard')
        doubled = np.concatenate([records, records.copy()])
        doubled['game'][len(records):] += 1000
        train, valid, dropped = fit.split(doubled, 4)
        self.assertGreater(dropped, 0)
        self.assertFalse(np.isin(shards.keys(train), shards.keys(valid)).any())


if __name__ == '__main__':
    unittest.main()
