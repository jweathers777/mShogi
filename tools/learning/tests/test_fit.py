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

    def test_fixed_updates_keep_full_batches_across_epoch_boundaries(self):
        config = dict(shards=[str(FIXTURE / 'selfplay.shard')], width=4, fixed_updates=7,
                      batch_size=64, validation_modulus=4, threads=1)
        with tempfile.TemporaryDirectory() as out:
            report = fit.fit(config, out)
            self.assertEqual(report['selected']['updates'], 7)
            self.assertEqual(report['selected']['examples_seen'], 7 * 64)
            self.assertEqual(report['selected'], report['history'][-1])
            resumed = fit.fit(config, out, resume=True)
            self.assertEqual(resumed['selected']['model'], report['selected']['model'])

    def test_fit_exports_each_epoch_and_refuses_to_overwrite(self):
        config = dict(shards=[str(FIXTURE / 'selfplay.shard')], width=16, epochs=2, batch_size=64,
                      validation_modulus=4, feature_map=ct.KING_MIRROR_4, activation='screlu',
                      output_buckets=8, bypass=True)
        with tempfile.TemporaryDirectory() as out:
            report = fit.fit(config, out, resume=True)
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

    def test_mid_epoch_checkpoint_and_resume_reproduce_uninterrupted_optimizer(self):
        import torch
        config = dict(shards=[str(FIXTURE / 'selfplay.shard')], width=16, epochs=3,
                      batch_size=64, validation_modulus=4, threads=1)
        plan = dict(decay_updates=9, matched_update=7)
        with tempfile.TemporaryDirectory() as tmp:
            full, resumed = (Path(tmp) / s for s in ('full', 'resumed'))
            expected = fit.fit(config, full, trajectory=plan)
            first = fit.fit(config, resumed, trajectory=plan, stop_epoch=1)
            self.assertFalse(first['complete'])
            self.assertEqual(first['selected']['updates'], 5)

            def interrupt(out, entry):
                if entry['updates'] == 7:
                    raise InterruptedError('saved intermediate checkpoint')

            with self.assertRaises(InterruptedError):
                fit.fit(config, resumed, resume=True, trajectory=plan, checkpoint=interrupt)
            mid = torch.load(resumed / 'latest.pt', weights_only=False)
            self.assertEqual((mid['state']['epoch'], mid['state']['cursor']), (1, 2))
            self.assertEqual(mid['state']['matched']['examples_seen'], 261 + 128)
            actual = fit.fit(config, resumed, resume=True, trajectory=plan)
            self.assertTrue(actual['complete'])
            for key in ('matched', 'selected'):
                self.assertEqual(actual[key]['model'], expected[key]['model'])
                self.assertEqual(actual[key]['validation_loss'], expected[key]['validation_loss'])
            self.assertEqual(actual['selected']['updates'], 15)
            self.assertEqual(actual['selected']['examples_seen'], 783)
            for name in ('model', 'optimizer'):
                left, right = (torch.load(folder / 'latest.pt', weights_only=False)[name]
                               for folder in (full, resumed))
                if name == 'model':
                    self.assertTrue(all(torch.equal(left[k], right[k]) for k in left))
                else:
                    self.assertEqual(left['param_groups'], right['param_groups'])
                    for k, row in left['state'].items():
                        self.assertTrue(all(torch.equal(v, right['state'][k][n]) for n, v in row.items()))
            self.assertEqual(left['param_groups'][0]['lr'], fit.DEFAULTS['final_learning_rate'])

    def test_initialization_refuses_starts_that_change_the_scores(self):
        vectors = json.loads((FIXTURE / 'f1-vectors.json').read_text())
        f1 = (ROOT / f'desktop/src-tauri/models/{vectors["model_sha256"]}.nnue').read_bytes()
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
