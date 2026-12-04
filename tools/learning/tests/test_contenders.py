import unittest
from unittest.mock import patch

import numpy as np
import torch

from tools.experiments.core import encode
from tools.learning import network
from tools.learning.tests.test_training import MemoryStore
from tools.learning.bootstrap import practical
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

    def test_calibration_minimizes_actual_exported_score(self):
        model = network.Network(4)
        with torch.no_grad():
            for p in model.parameters():
                p.zero_()
            model.head.bias[:] = 0.49
        inputs = torch.tensor([[[1, 2], [3, 4]]], dtype=torch.int16)
        raw = network.export(model)
        scale = calibration.calibration_scale(
            raw, inputs, np.array([1]), np.array([1.0])
        )
        self.assertEqual(scale, 103)
        self.assertEqual(
            convergence.exported_scores(
                calibration.scale_head(raw, scale), inputs
            ).item(),
            1,
        )

    def test_cannot_freeze_a_premature_offline_comparison(self):
        c = convergence
        store = MemoryStore()
        last = dict(training_id="a" * 64, step=49740)
        store[f"{c.PREFIX}/trunk.json"] = encode(
            dict(
                reason="fork",
                epoch=60,
                last=last,
                parent=dict(training_id=c.SOURCE, step=16580),
            )
        )
        store[f"{c.PREFIX}/constant.json"] = encode(
            dict(
                lane="constant",
                parent=last,
                epoch=80,
                last=dict(training_id="b" * 64, step=66320),
            )
        )
        with self.assertRaisesRegex(ValueError, "incomplete"):
            calibration.checkpoint_refs(store, {})
        self.assertNotIn(f"{c.PREFIX}/offline-checkpoints.json", store)

    def test_missing_tie_break_pair_cannot_select_a_model(self):
        rows = [dict(family=str(i), pair_score=0.5) for i in range(96)]
        missing = [r.copy() for r in rows]
        missing[-1]["pair_score"] = None
        with (
            patch.object(practical, "read", return_value=dict(chosen=["a", "b"])),
            patch.object(practical, "read_range", side_effect=[rows, missing]),
            self.assertRaisesRegex(ValueError, "all 96"),
        ):
            practical.lock(None, {}, None, None)

    def test_equal_time_gate_at_each_look(self):
        self.assertEqual(practical.outcome(192, 0.49), "stop")
        self.assertEqual(practical.outcome(192, 0.515), "continue")
        self.assertEqual(practical.outcome(192, 0.53), "seek-formal-approval")
        self.assertEqual(practical.outcome(384, 0.506), "stop")
        self.assertEqual(practical.outcome(384, 0.508), "seek-formal-approval")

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
