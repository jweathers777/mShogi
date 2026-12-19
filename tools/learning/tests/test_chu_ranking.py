"""Regression cases for signs, ties and matched search work in the Chu ranking study."""

import unittest
from unittest.mock import patch
import torch

from tools.learning.campaigns import msh1357_eval as metrics, msh1357_fit as fit, msh1357_pairs as pairs


class ChuRanking(unittest.TestCase):
    def test_matched_objective_changes_only_the_ordering_gradient(self):
        y = torch.full((64,), 0.5)
        cp = torch.tensor([[300.0, -100.0]] * 32)
        values = torch.zeros(64, requires_grad=True)
        a = fit.objective(values, y, cp, 0)
        a.backward()
        self.assertTrue(torch.equal(values.grad, torch.zeros(64)))
        values.grad = None
        b = fit.objective(values, y, cp, 0.02)
        b.backward()
        self.assertLess(float(values.grad[0]), 0)
        self.assertGreater(float(values.grad[1]), 0)
        self.assertAlmostEqual(float(values.grad[0] + values.grad[1]), 0)

    def test_judge_ties_and_material_inversions(self):
        self.assertEqual(
            metrics.paired([100, -120, 0, 9], [-1, -1, 50, 0]),
            dict(n=3, judge_ties=1, right=1, ties=1, wrong=1, material=2, material_wrong=1),
        )

    def test_aligns_deeper_child_to_same_completed_depth(self):
        def probe(model, requests):
            if len(requests) == 2:
                return [dict(depth=d, score=30, nodes=8000, terminal=None) for d in (4, 5)]
            self.assertEqual(requests, [dict(record='b', depth=4, nodes=8000)])
            return [dict(depth=4, score=-20, terminal=None)]

        with patch.object(pairs.panels, 'probe', probe):
            self.assertEqual(
                pairs.same_depth(['a', 'b'], 8000),
                dict(budget=8000, depth=4, child_cp=[30, -20], achieved=[4, 5], nodes=[8000, 8000]),
            )


if __name__ == '__main__':
    unittest.main()
