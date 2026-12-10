"""Preserve original Chess samples, split roles and scale-probe arithmetic."""
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from tools.learning import chess_template as ct, fit, shards, template
from tools.learning.campaigns import msh556_stages as stages

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'tools/learning/fixture'


class StageTests(unittest.TestCase):
    def test_both_perspectives_round_trip_and_alias_in_mover_coordinates(self):
        for fen in ct.FIXTURE_FENS:
            cases = []
            for side, turn in enumerate(('white', 'black')):
                relative, _ = ct.encode_fen(fen, ct.PIECE_SQUARE, 1)
                row = dict(inputs=relative, side=turn, result_to_move=0.5,
                           teacher_cp=-321, ply=23)
                data = stages.pack_classical(row, 25, 82)
                board = np.frombuffer(data, shards.CHESS)
                actual, _ = shards.chess_inputs(board, ct.PIECE_SQUARE, 1)
                self.assertEqual([[x for x in sorted(half) if x != 768] for half in actual[0]],
                                 relative)
                self.assertEqual(tuple(board[name][0] for name in
                                       ('side', 'result', 'score', 'ply', 'line', 'game')),
                                 (side, 1, -321, 23, 25, 82))
                cases.append(shards.keys(board)[0])
            self.assertEqual(*cases)
            row['inputs'] = [relative[0], []]
            with self.assertRaisesRegex(ValueError, 'opponent'):
                stages.pack_classical(row, 25, 82)

    def test_scale_probes_track_reference_scores_and_keep_the_transformer(self):
        vectors = json.loads((FIXTURE / 'f1-vectors.json').read_text())
        f1 = (ROOT / 'desktop/src-tauri/models' / (vectors['model_sha256'] + '.nnue')).read_bytes()
        cases = [(*inputs, bucket) for inputs, bucket in
                 (ct.encode_fen(r['fen'], ct.PIECE_SQUARE, 1) for r in vectors['positions'])]
        self.assertEqual(stages.scaled(f1, 100), f1)
        for percent in (85, 115):
            scaled = stages.scaled(f1, percent)
            for name in ('rows', 'bias'):
                np.testing.assert_array_equal(template.decode(f1)[3][name],
                                              template.decode(scaled)[3][name])
            scores = template.integer_scores(scaled, cases)
            for score, pos in zip(scores, vectors['positions'], strict=True):
                self.assertLessEqual(abs(score - pos['score_cp'] * percent / 100), 1.0)

    def test_validation_can_hold_whole_opening_lines_across_repeated_games(self):
        _, records = shards.read(FIXTURE / 'selfplay.shard')
        repeated = records.copy()
        repeated['game'] += 1000
        train, valid, _ = fit.split(np.concatenate((records, repeated)), 4, 'line')
        self.assertFalse(set(train['line']).intersection(valid['line']))

    def test_archived_partitions_cannot_be_mixed(self):
        with tempfile.TemporaryDirectory() as output:
            shard = str(FIXTURE / 'selfplay.shard')
            with self.assertRaisesRegex(ValueError, 'original family'):
                fit.fit(dict(width=16, shards=[shard], validation_shards=[shard]), output)
