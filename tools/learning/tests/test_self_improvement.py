"""Controls specific to the iterative Chess learning campaign."""

import unittest
from pathlib import Path

import mshogi_learning as native

from tools.experiments.core import digest


class LearnedSupplierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bundle = Path(__file__).resolve().parents[3] / "desktop/src-tauri/models"
        cls.model = next(bundle.glob("a2124a2b*.nnue")).read_bytes()
        cls.identity = digest(cls.model)

    def test_learned_search_checks_model_and_replays_both_colors(self):
        queries = [({"moves": moves}, 3, 4096) for moves in ([], ["e2e4"])]
        results = native.judge_roots(queries, self.model, self.identity)
        for (root, _, _), row in zip(queries, results, strict=True):
            self.assertEqual(row["evaluator"], self.identity)
            self.assertEqual(row["inputs"], list(native.encode_roots([root])[0]))
            self.assertEqual((row["depth"], row["kind"]), (3, "move"))
        with self.assertRaises(ValueError):
            native.judge_roots(queries, self.model, "0" * 64)

    def test_node_limited_label_matches_an_independent_complete_depth(self):
        root = {"moves": ["e2e4", "e7e5"]}
        (bounded,) = native.judge_roots([(root, 24, 1024)], self.model, self.identity)
        self.assertGreater(bounded["replay_nodes"], 0)
        (complete,) = native.judge_roots(
            [(root, bounded["depth"], 65536)], self.model, self.identity
        )
        self.assertEqual(complete["replay_nodes"], 0)
        self.assertEqual(complete["nodes"], bounded["replay_nodes"])
        self.assertEqual(
            (bounded["action"], bounded["score"]),
            (complete["action"], complete["score"]),
        )

    def test_self_play_moves_are_model_selected_and_labels_are_deferred(self):
        settings = dict(
            play_nodes=4096,
            play_depth=3,
            teacher_nodes=8192,
            teacher_depth=6,
            table_mb=4,
            max_plies=6,
        )
        (game,) = native.learned_games(
            [{"moves": []}], [556], settings, self.model, self.identity
        )
        self.assertEqual(len(game["moves"]), 6)
        observations = native.judge_roots(
            [({"moves": game["moves"][:i]}, 3, 4096) for i in range(6)],
            self.model,
            self.identity,
        )
        self.assertEqual(game["moves"], [r["action"] for r in observations])
        self.assertEqual(
            game["play_work"], [[r["depth"], r["nodes"]] for r in observations]
        )
        self.assertEqual(game["play_evaluator"], self.identity)
        self.assertIsNone(game["outcome"])
        self.assertEqual(game["teacher_work"], [])
        self.assertEqual(game["samples"], [])

    def test_trajectory_aliases_include_transposed_and_terminal_inputs(self):
        moves = ["e2e4", "e7e5", "g1f3", "b8c6"]
        (inputs,) = native.encode_trajectories([({"moves": []}, moves, [0, 2, 4])])
        independent = native.encode_roots([{"moves": moves[:i]} for i in [0, 2, 4]])
        self.assertEqual(inputs, independent)
        (transposed,) = native.encode_roots(
            [{"moves": ["g1f3", "b8c6", "e2e4", "e7e5"]}]
        )
        self.assertEqual(inputs[-1], transposed)
        with self.assertRaisesRegex(ValueError, "increase"):
            native.encode_trajectories([({"moves": []}, moves, [4, 2])])
