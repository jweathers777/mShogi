"""Source and target coordinate, safety, and sibling perspective regressions."""

import unittest

import numpy as np

from tools.learning import chu_template as chu, template
from tools.learning.campaigns import msh2922 as probe, msh2922_mapping as mapping


class ChuTransfer(unittest.TestCase):
    def test_selected_fixture_bounds_and_widening(self):
        facts = mapping.fixture_checks()
        self.assertEqual(len(facts[probe.CHESS_ID]['widening']), 8)
        self.assertGreater(facts[probe.CHESS_ID]['accumulator_bound'], template.I16)

    def test_vectorized_readout_and_aliases(self):
        raw = (mapping.ROOT / 'desktop/src-tauri/models' / (probe.CHESS_ID + '.nnue')).read_bytes()
        shape, parts, _, _ = mapping.project(raw, 'chess', common=True)
        data = template.encode(shape, chu.PROFILE, chu.PIECE_SQUARE, parts)
        rows = np.zeros(4, chu.DTYPE)
        # Gold promoted to Rook and original Rook share the same donor row.
        rows['board'][0, 7] = 28
        rows['board'][1, 7] = 16
        rows['board'][2, 8] = 16
        rows['board'][3, 136] = 57
        rows['side'][3] = 1
        groups = probe.table_classes(parts['rows'], rows)
        self.assertEqual(groups[0], groups[1])
        self.assertNotEqual(groups[1], groups[2])
        self.assertEqual(groups[1], groups[3])
        inputs, _ = chu.inputs(rows, chu.PIECE_SQUARE, 1)
        cases = [(a[a < chu.INPUTS], b[b < chu.INPUTS], 0) for a, b in inputs]
        scores, _ = probe.forward(parts, rows)
        self.assertEqual(scores.tolist(), template.integer_scores(data, cases))

    def test_sibling_order_from_original_mover(self):
        rows = np.zeros(3, chu.DTYPE)
        rows['board'][:, 0] = [16, 16, 17]
        root = dict(
            rows=rows,
            truth=np.array([80, 80, -25]),
            children=None,
            role='fork',
            phase='fork',
            family=0,
            ply=0,
        )
        scores = np.array([-43, -43, 0])
        report = probe.ranking(root, scores, scores, None, {15: 1, 16: 2}, 'shogi', False, None, None)
        self.assertEqual(report['groups']['all']['right'], 2)
        self.assertEqual(report['groups']['all']['judge_ties'], 1)
        self.assertEqual(report['groups']['consequential']['n'], 2)
        self.assertEqual(report['best_tied'], 2)
        self.assertEqual(report['regret_cp'], 0)
