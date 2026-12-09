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


class StudyTests(unittest.TestCase):
    def test_stratified_temporal_positions_and_probability_match_training(self):
        import torch
        from tools.learning import trainer
        from tools.learning.iteration import supply

        rows = [dict(ply=i * 2) for i in range(64)]
        first = supply.sample(rows, "family")
        self.assertEqual(len(first), 16)
        self.assertEqual([r["ply"] // 8 for r in first], list(range(16)))
        self.assertEqual(first, supply.sample(rows[::-1], "family"))
        for cp in (-800, -15, 0, 180, 1200):
            self.assertAlmostEqual(
                supply.probability(cp),
                float(trainer._soft_labels(torch.tensor(cp, dtype=torch.float64))),
            )

    def test_historical_aliases_and_matched_recipes(self):
        from tools.learning.bootstrap import pv_data as roles
        from tools.learning.iteration import corpus, fit, study_checks, supply

        for bit in (roles.SEALED, roles.MONITOR, roles.TRAIN | roles.PROTECTED):
            for split in ("train", "validation"):
                self.assertFalse(corpus.role_match(split, bit, True, True))
        self.assertFalse(corpus.role_match("validation", roles.PROTECTED, False, True))
        self.assertTrue(corpus.role_match("validation", roles.PROTECTED, True, True))
        self.assertTrue(corpus.role_match("train", roles.TRAIN, True, True))
        self.assertEqual(len(fit.recipes(supply.SHALLOW)), 6)
        self.assertEqual(len(fit.recipes(supply.DEEP)), 7)
        for tier in (supply.SHALLOW, supply.DEEP):
            arms = fit.recipes(tier)
            for name, base in study_checks.contrasts(tier == supply.DEEP):
                if base != "initial-parent" and name.startswith("mixed") and base.startswith("old"):
                    self.assertEqual(arms[name][:2], arms[base][:2])
                    self.assertNotEqual(arms[name][2], arms[base][2])

    def test_iteration_batch_supplies_completion_topic_to_the_actual_request(self):
        from unittest.mock import patch
        from tools.experiments.core import decode
        from tools.learning.iteration import batch, common
        from tools.learning.tests.test_bootstrap import Evidence

        store = Evidence()
        cloud = dict(
            project="mshogi", region="us-central1", store_uri=common.EVIDENCE,
            service_account="worker@mshogi.iam.gserviceaccount.com",
        )
        settings = dict(operation="clock", tasks=1, image="repo/image@sha256:" + "a" * 64)
        with patch.object(batch.subprocess, "run") as call, patch.object(batch, "wait") as waiter:
            batch.submit(store, "fixture", settings, cloud)
        self.assertIn("fixture", call.call_args.args[0])
        waiter.assert_called_once_with(store, "fixture")
        topic = "projects/mshogi/topics/mshogi-batch-events"
        self.assertEqual(decode(store["jobs/fixture/cloud.json"])["notification_topic"], topic)
        self.assertEqual(
            decode(store["jobs/fixture/batch.json"])["notifications"],
            [dict(pubsubTopic=topic, message=dict(type="JOB_STATE_CHANGED"))],
        )

    def test_dual_model_clock_manifest_and_swapped_colors(self):
        from tools.learning.bootstrap import matches, decision
        from tools.experiments.core import encode
        from tools.learning.tests.test_bootstrap import Evidence

        store, evidence = Evidence(), Evidence()
        for name in ("descendant", "qualified"):
            store["fits/" + name + ".json"] = encode(dict(run=dict(model_id=name)))
        store["baseline.json"] = encode(
            dict(settings=dict(evaluator="classical", binary_sha256="engine"))
        )
        cfg = dict(
            image="phase",
            series="width",
            openings_sha256="bank",
            slots=2,
            opponent="qualified",
        )
        players = [
            dict(model_identity=n, model_sha256=n, executable_sha256="engine")
            for n in ("descendant", "qualified")
        ]
        op = dict(id="human-0", family="one", moves=[])
        controls = matches.config("test", op, players, False)
        self.assertEqual(
            matches.config("test", op, players, True)["engines"], players[::-1]
        )

        def record():
            evidence["matches/width/descendant/configuration.json"] = encode(
                dict(
                    partition="width",
                    candidate="descendant",
                    openings_sha256="bank",
                    slots=2,
                    image="phase",
                    config=controls,
                )
            )

        args = store, evidence, {"width": [op]}, cfg, "descendant", 0, 0, "width"
        record()
        self.assertEqual(decision.read_pairs(*args), [])
        for player, field in [
            (0, "executable_sha256"),
            (1, "executable_sha256"),
            (0, "model_sha256"),
            (1, "model_identity"),
        ]:
            original = players[player][field]
            players[player][field] = "wrong"
            record()
            with self.assertRaisesRegex(ValueError, "both registered"):
                decision.read_pairs(*args)
            players[player][field] = original


class SelfPlayDatasetTests(unittest.TestCase):
    def test_final_teacher_metadata_replaces_deferred_pilot_settings(self):
        from tools.learning.bootstrap import generation
        from tools.learning.iteration import supply

        raw = dict(
            game=dict(settings=generation.settings(True, supply.SHALLOW)),
            samples=[
                dict(
                    ply=8,
                    labels={
                        "selected": dict(depth=11, nodes=524288, replay_nodes=386121)
                    },
                )
            ],
        )
        saved = supply.joined_game(raw, supply.DEEP)
        self.assertEqual(
            (saved["settings"]["teacher_nodes"], saved["settings"]["teacher_depth"]),
            (524288, 24),
        )
        self.assertEqual(saved["mover_settings"]["play_nodes"], 16384)
        self.assertEqual(saved["teacher_work"], [[8, 11, 910409]])
        self.assertEqual(saved["teacher_replay_work"], [[8, 386121]])
        self.assertEqual(raw["game"]["settings"]["teacher_depth"], 16)

    def test_published_dataset_round_trip_and_game_ply_join(self):
        import tempfile
        from tools.learning import assets, generate
        from tools.learning.iteration import corpus
        from tools.learning.tests.test_training import MemoryStore, make_dataset

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive_dir = root / "archive"
            prior = make_dataset(archive_dir)
            remote = MemoryStore()
            assets.publish(archive_dir, prior, remote)
            family = next(
                str(i) for i in range(100) if generate.partition(str(i)) == "train"
            )
            op = dict(
                id="g",
                family=family,
                role="train",
                cluster="joined",
                moves=["e2e4", "e7e5"],
            )
            game = dict(
                moves=["g1f3", "b8c6"], seed=19, selected_plies=[1], first_score_twice=1
            )
            (observed,) = native.encode_roots(
                [dict(moves=op["moves"] + game["moves"][:1])]
            )
            study = [
                dict(
                    id="g",
                    cluster="joined",
                    role="train",
                    old=dict(ply=0),
                    self_play=dict(
                        inputs=observed, scores=dict(selected=7), outcome=0.5, ply=1
                    ),
                )
            ]
            reserved = [dict(id="reserve", family="held", moves=["d2d4", "d7d5"])]
            key = corpus.publish_self_play(
                remote, root, study, [op], {"g": game}, reserved, dict(archive=prior)
            )
            assets.fetch(root / "restored", key, remote)
            dataset = assets.Dataset(root / "restored", key)
            (sample,) = dataset.rows("train")
            (g,) = dataset.rows("games")
            (opening,) = dataset.rows("openings")
            (registration,) = dataset.rows("reserved")
            self.assertEqual(
                (sample["game_id"], g["opening_id"]), (opening["id"], opening["id"])
            )
            self.assertEqual(
                (sample["family"], g["family"], opening["family"]), (family,) * 3
            )
            self.assertEqual((sample["cluster"], g["cluster"]), ("joined", "joined"))
            (replayed,) = native.encode_roots(
                [dict(moves=opening["moves"] + g["moves"][: sample["ply"]])]
            )
            self.assertEqual(sample["inputs"], list(replayed))
            self.assertEqual(registration["opening"], reserved[0])
