import unittest

import torch

from tools.learning import network
from tools.learning.bootstrap import (
    calibration,
    convergence,
    fresh_openings,
    move_panel,
)


class ContenderTests(unittest.TestCase):
    def test_scale_changes_only_the_integer_output_head(self):
        model = network.Network(4)
        with torch.no_grad():
            model.head.weight[:] = (
                torch.tensor([1, -1, 3, -3, 5, -5, 7, -7]) / network.HEAD_SCALE
            )
            model.head.bias[:] = -3 / network.OUTPUT_SCALE
        raw = network.export(model)
        self.assertEqual(raw, calibration.scale_head(raw, 100))
        scaled = calibration.scale_head(raw, 150)
        a, b, _, _ = network.read_model(raw)
        x, y, h, bias = network.read_model(scaled)
        self.assertTrue(torch.equal(a, x) and torch.equal(b, y))
        self.assertEqual(h.tolist(), [2, -2, 5, -5, 8, -8, 11, -11])
        self.assertEqual(bias, -5)

    def test_family_bridge_retains_old_aliases(self):
        old = [dict(root="a", prefix="b", family="c")]
        new = [
            dict(root="d", prefix="e"),
            dict(root="d", prefix="c"),
            dict(root="f", prefix="g"),
        ]
        banned = fresh_openings.families(old, new)
        self.assertIn(new[0]["family"], banned)
        self.assertNotIn(new[2]["family"], banned)

    def test_disagreeing_calibrated_move_can_advance(self):
        zero = convergence.MODEL
        names = [zero, "best-loss", "best-moves"]
        rows = []
        for n in range(32):
            rows.append(
                dict(
                    family=str(n),
                    moves={
                        i: dict(move=m, nps=500) for i, m in zip(names, ["a", "a", "b"])
                    },
                    judgments={"a": dict(value=0.45), "b": dict(value=0.50)},
                )
            )
        exports = {
            i: dict(metrics=dict(mse=v), family_mse={str(k): v for k in range(32)})
            for i, v in zip(names, [0.14, 0.13, 0.15])
        }
        chosen, metrics = move_panel.shortlist(exports, rows)
        self.assertEqual(chosen, ["best-loss", "best-moves"])
        self.assertEqual(metrics["best-moves"]["changed_moves"], 32)
