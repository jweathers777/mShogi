"""Regression tests for learned search leaves and cohort admission."""

from pathlib import Path
import unittest
from unittest import mock
import mshogi_learning as native
from tools.experiments.core import digest
from tools.learning.iteration import common
from tools.learning.leaf import supply


class LearnedLeafTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The campaign constant names F1's original export; the bundle holds its
        # exact re-encoding, whose scores are identical.
        bundle = Path(__file__).resolve().parents[3] / "desktop/src-tauri/models"
        cls.model = next(bundle.glob("*.nnue")).read_bytes()
        cls.patch = mock.patch.object(common, "MODEL", digest(cls.model))
        cls.patch.start()

    @classmethod
    def tearDownClass(cls):
        cls.patch.stop()

    def test_both_perspectives_reconstruct_completed_search(self):
        for moves in (["e2e4"], ["e2e4", "e7e5"], ["g1f3", "d7d5", "d2d4"]):
            r = supply.search(moves, 12, 16384, self.model, True)
            t = r["tip"]
            self.assertEqual(t["sign"], (-1) ** (len(r["pv"]) + 1))
            (tip,) = native.encode_roots([{"moves": moves + r["pv"]}])
            self.assertEqual(t["inputs"], list(tip))
            self.assertGreater(r["replay_nodes"], 0)
            self.assertIsNone(t["reason"])
            self.assertEqual(r["score"], -t["sign"] * t["native_cp"])
        bounded = supply.search(["e2e4", "e7e5"], 24, 1024, self.model)
        self.assertEqual(
            (bounded["bounded_score"], bounded["score"], bounded["depth"]), (-2, 15, 3)
        )

    def test_terminal_pv_with_finite_zero_score_is_ineligible(self):
        fen = "8/8/8/8/8/3k4/r7/K7 w - - 0 1"
        (v,) = native.project_roots(
            [({"fen": fen}, 24, 524288, False)], self.model, common.MODEL
        )
        self.assertEqual(v["kind"], "move")
        self.assertEqual(v["pv_outcome"], {"draw": "dead_position"})
        self.assertFalse(supply.finite(v))

    def test_authoritative_dead_position_precedes_a_longer_search_line(self):
        # Both bounded proposers on this pilot position continued past the
        # capture that left only same-colored bishops and the two kings.
        fen = "8/6b1/6P1/3k4/3p4/3K4/7B/8 b - - 9 67"
        for d, n in ((10, 16384), (24, 131072)):
            (v,) = native.project_roots(
                [({"fen": fen}, d, n, False)], self.model, common.MODEL
            )
            self.assertEqual(v["pv"], "d5e6 h2c7 e6f5 c7b6 f5g6 b6d4".split())
            self.assertEqual(v["pv_outcome"], {"draw": "dead_position"})
            self.assertTrue(v["pv_after_outcome"])
            self.assertFalse(supply.finite(v))

    def test_reused_training_input_is_never_a_fresh_monitor(self):
        k = "15" * 32
        masks = ({bytes.fromhex(k): 1}, set(), set(), set())
        self.assertTrue(supply.permitted(k, masks, False))
        self.assertFalse(supply.permitted(k, masks, True))
        masks[1].add(k)
        self.assertFalse(supply.permitted(k, masks, False))


class TrainingChoices(unittest.TestCase):
    def test_pre_panel_rule_uses_earliest_nonzero_paired_near_minimum(self):
        from tools.learning.leaf import study

        src = ["human", "human", "legal", "legal"]

        def observation(step, values):
            return dict(step=step, bce=study.describe(values, src), leaf_family=values)

        curves = [
            observation(0, [0.1] * 4),
            observation(512, [0.6] * 4),
            observation(1024, [0.5, 0.52, 0.5, 0.47]),
            observation(2048, [0.5] * 4),
        ]
        self.assertEqual(study.choose(curves, src), 1024)
        curves[2] = observation(1024, [0.501] * 4)
        self.assertEqual(study.choose(curves, src), 2048)

    def test_rejected_query_descendants_are_held(self):
        from tools.learning.leaf import data

        obs = dict(
            ply=0,
            keys=[],
            proposers=[dict(pv=["e2e4", "e7e5"])],
            alternates=[("d2d4", dict(pv=["d7d5"]))],
            branches=[
                dict(move="g1f3", shallow=dict(pv=["b8c6"]), repeat=dict(pv=["g8f6"]))
            ],
        )
        held = data.exposure(dict(moves=[]), dict(game=dict(moves=[])), obs)
        for line in (
            ["e2e4", "e7e5"],
            ["d2d4", "d7d5"],
            ["g1f3", "b8c6"],
            ["g1f3", "g8f6"],
        ):
            self.assertTrue(set(supply.path_keys([], line)) <= held)

    def test_families_precede_repeats_and_shadow_preserves_sources(self):
        from tools.learning.leaf import data

        rows = [
            dict(family=f"{s}-{i}", quarter=j, source=s, origin=s, root=f"{s}-{i}-{j}")
            for s in ("human", "legal")
            for i in range(6)
            for j in (0, 1)
        ]
        chosen = data.balanced(rows, 12)
        self.assertEqual(len(set(r["family"] for r in chosen)), 12)
        shadow = data.shadow(rows, 8)
        self.assertEqual(len(shadow), 8)
        self.assertEqual(sum(r["source"] == "human" for r in shadow), 4)

    def test_matched_support_and_residuals_count_independent_families(self):
        from tools.learning.leaf import study

        count = dict(rows=1500, families=1023)
        corpus = dict(counts=dict(retained=count))
        self.assertFalse(study.support(corpus))
        count["families"] += 1
        self.assertTrue(study.support(corpus))
        strata = study.stratify([0.0, 0.0, 1.0], ["a", "a", "b"], {"all": [0, 1, 2]})
        self.assertEqual(strata["all"], dict(n=3, families=2, mean=0.5, se=0.5))

    def test_finite_repeat_keeps_ties_and_proposal_inclusion_weights(self):
        from tools.learning.leaf import quality

        ref = dict(
            gap=-50,
            repeat_gap=20,
            bias=0.1,
            absolute=0.2,
            improvement=0.05,
            agreement=0,
        )
        sample = [
            ("a", "50+", -50, 1, ref),
            ("a", "tie", 0, 4, None),
            ("b", "1-9", 4, 1, {}),
        ]
        out = quality.describe(sample)
        self.assertEqual(out["sampled"]["tie"], 1)
        self.assertEqual(out["frequency"]["tie"], 4)
        self.assertEqual((out["reversals"], out["requested"], out["finite"]), (1, 2, 1))

    def test_failure_receipt_preserves_live_terminal_event(self):
        from unittest.mock import patch
        from tools.experiments import gcp
        from tools.experiments.core import encode, decode
        from tools.learning.iteration import batch
        from tools.learning.tests.test_bootstrap import Evidence

        store = Evidence()
        store["jobs/test/cloud.json"] = encode(dict(notification_topic="topic"))
        job = dict(name="test", uid="uid", status=dict(state="FAILED"))
        event = dict(
            job=job,
            completion_source="pubsub-terminal-event",
            notification=dict(jobUid="uid"),
        )
        with patch.object(
            gcp, "wait_for_completion", side_effect=gcp.BatchJobFailed(event)
        ):
            receipt = batch.wait(store, "test")
        self.assertEqual(receipt, decode(store["jobs/test/completion.json"]))
        self.assertEqual(
            (receipt["uid"], receipt["state"], receipt["notification"]),
            ("uid", "FAILED", event["notification"]),
        )

    def test_trajectory_child_keeps_assigned_split_and_no_counterfactual_outcomes(self):
        import tempfile
        from tools.learning import assets, generate
        from tools.learning.iteration import corpus
        from tools.learning.leaf import campaign
        from tools.learning.tests.test_training import MemoryStore, make_dataset

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote = MemoryStore()
            parent = make_dataset(root / "archive")
            assets.publish(root / "archive", parent, remote)
            family = next(
                str(i) for i in range(200) if generate.partition(str(i)) == "test"
            )
            opening = dict(
                id="fresh", family=family, cluster=family, role="fresh", moves=["e2e4"]
            )
            reserved = dict(id="monitor", family="monitor", moves=["d2d4"])
            game = dict(
                moves=["e7e5"], seed=1, selected_plies=[0], assigned_split="train"
            )
            child = corpus.publish_self_play(
                remote,
                root,
                [],
                [opening],
                {"fresh": game},
                [reserved],
                dict(projection="forced-child-pointwise", archive=parent),
                source=campaign.STORE,
            )
            assets.fetch(root / "reader", child, remote)
            saved = assets.Dataset(root / "reader", child)
            (g,) = saved.rows("games")
            self.assertEqual(
                (g["family"], g["assigned_split"], g["moves"]),
                (family, "train", ["e7e5"]),
            )
            self.assertEqual(list(saved.rows("train")), [])
            self.assertEqual(next(saved.rows("reserved"))["opening"], reserved)
            self.assertEqual(saved.manifest["source"], campaign.STORE)

    def test_midpoint_requires_both_cost_conditions(self):
        from tools.learning.leaf.comparisons import delta, stop_expansion

        measured = delta(
            [1.0, 3.0, 2.0, 2.0, 2.0, 2.0], [0.0] * 6, ["human"] * 2 + ["legal"] * 4
        )
        self.assertAlmostEqual(measured["mean"], 2.0)
        self.assertAlmostEqual(measured["se"], 0.5)
        anchor = dict(mean=0.00031, se=0.0002)
        test = dict(bce=measured, anchor=anchor)
        self.assertFalse(stop_expansion(test))
        anchor["se"] = 0.0001
        self.assertTrue(stop_expansion(test))
        measured["mean"] = 0.5
        self.assertFalse(stop_expansion(test))
