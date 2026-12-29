import unittest

import numpy as np
import torch

from tools.learning import chu_template as chu, template
from tools.learning.campaigns import msh13512 as refit, msh13512_screen as screen


class RefitControls(unittest.TestCase):
    def test_shared_fold_at_bounds_and_integer_roundtrip(self):
        torch.manual_seed(10)
        model = refit.Refit(4, True)
        with torch.no_grad():
            model.shared.weight[:-1].uniform_(-3, 3)
        model.constrain()
        rows = np.zeros(2, chu.DTYPE)
        rows['board'][0, [0, 60]] = [20, 82]
        rows['board'][1] = rows['board'][0]
        rows['side'][1] = 1
        x, b = refit.inputs(rows)
        net = model.folded()
        torch.testing.assert_close(net(x, b), model(x, b))
        raw = template.export(net)
        fast, _ = refit.exported_scores(raw, net, rows)
        cases = [(a[a < chu.INPUTS].tolist(), c[c < chu.INPUTS].tolist(), 0) for a, c in x]
        np.testing.assert_array_equal(fast, template.integer_scores(raw, cases))

    def test_native_bypass_sign_square_and_tempo(self):
        rows = np.zeros(2, chu.DTYPE)
        rows['board'][0, [0, 17]] = [40, 82]
        rows['board'][1] = rows['board'][0]
        rows['side'][1] = 1
        table = np.zeros((41, 144), dtype=int)
        table[39, 0], table[40, 143 - 17] = 159, 220
        raw = refit.linear_export(table, 7)
        x, _ = refit.inputs(rows)
        cases = [(a[a < chu.INPUTS].tolist(), c[c < chu.INPUTS].tolist(), 0) for a, c in x]
        self.assertEqual(template.integer_scores(raw, cases), [-54, 68])
        np.testing.assert_array_equal(refit.classical_scores(rows, table, 7), [-54, 68])

    def test_missing_game_bounds_and_reused_colors(self):
        pair = [dict(family=4, swap=0, score=1), dict(family=4, swap=1, score=None)]
        result = screen.paired_scores(pair)
        self.assertEqual((result['families'], result['missing']), (1, 1))
        self.assertEqual((result['lower']['mean'], result['upper']['mean']), (0.5, 1))
        self.assertEqual(result['bounded_family_ci95'], [0, 1])
        with self.assertRaises(ValueError):
            screen.paired_scores(pair + [pair[0]])

    def test_paired_strength_gate_counts_families_once(self):
        from tools.learning.campaigns import msh13512_analysis as analysis

        games = [
            dict(candidate='a', opponent='frozen', family=n, swap=side, score=(1 if n < 36 else 0))
            for n in range(48)
            for side in range(2)
        ]
        other = [dict(g, candidate='b') for g in games]
        self.assertTrue(analysis.strength_gate(games, other)['screen_classical'])
        other = [dict(g, score=None) for g in other]
        self.assertFalse(analysis.strength_gate(games, other)['screen_classical'])
        with self.assertRaises(ValueError):
            analysis.strength_gate(games, games)
