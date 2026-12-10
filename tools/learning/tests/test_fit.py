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
            self.assertEqual(fit.fit(config, out, resume=True)['history'], report['history'])
        with self.assertRaisesRegex(ValueError, 'unknown'):
            fit.configuration(dict(config, depth=3))


if __name__ == '__main__':
    unittest.main()
