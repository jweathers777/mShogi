import math
from pathlib import Path
import tempfile
import unittest

import torch

from tools.experiments.core import decode, digest, encode
from tools.learning import generate, lifecycle, network, trainer
from tools.learning.bootstrap import (
    pv_data as d,
    pv_fit as fit,
    pv_labels as labels,
    pv_selection as selection,
)
from tools.learning.tests.test_training import MemoryStore


class SearchLineTests(unittest.TestCase):
    def test_global_family_limit_and_source_mix(self):
        rows = [
            dict(source=s, id=f"{s}-{i}", family=f, ply=i)
            for s in ("book", "legal")
            for f in ("shared", s + "1", s + "2")
            for i in range(50)
        ]
        samples = list(d.selection_order(rows))
        self.assertEqual(len(samples), 24 * 5)
        self.assertTrue(
            all(
                sum(r["family"] == f for r in samples) == 24
                for f in {r["family"] for r in rows}
            )
        )
        self.assertEqual(samples, list(d.selection_order(reversed(rows))))

    def test_tip_sign_and_model_visible_partition_alias(self):
        row = dict(role=d.TRAIN, root="0" * 64)

        def branch(i, sign):
            return dict(
                reason=None,
                tip=[[i], [i + 1]],
                child=[[i + 2], [i + 3]],
                sign=sign,
                judge=dict(kind="finite", child_cp=999 if i == 1 else -999),
            )

        left, right = branch(1, -1), branch(11, 1)
        obs = dict(branches=[left, right])
        self.assertEqual(labels.admit(row, obs, {}, {})[0], "admitted")
        self.assertEqual(
            labels.admit(row, obs, {generate.input_key(left["tip"]): d.SEALED}, {})[0],
            "cross_split_alias",
        )
        self.assertEqual(
            labels.admit(row, obs, {}, {generate.input_key(right["child"]): d.MONITOR})[
                0
            ],
            "cross_split_alias",
        )
        _, sign, target, _ = fit.pair_data([dict(family="x", **obs)])
        self.assertEqual(sign.tolist(), [[-1, 1]])
        self.assertEqual(target.tolist(), [[-800, 800]])
        p = torch.tensor([[10.0, -50.0]]) * sign
        a, b = p[0]
        k = trainer.LOG_ODDS_PER_CP
        y = 1 / (1 + math.exp(1600 * k))
        expected = math.log1p(math.exp(k * (a - b))) - y * k * (a - b)
        self.assertAlmostEqual(
            float(fit.loss("ranking", p, target)[0]), float(expected), places=6
        )
        self.assertNotEqual(
            float(fit.loss("ranking", p, target)[0]),
            float(fit.loss("pointwise", p, target)[0]),
        )

    def test_reliability_with_two_material_families(self):
        store = MemoryStore()
        rows = []
        for i in range(48):
            vals = [100, 100] if i == 47 else [0, 100]
            rows.append(
                dict(
                    family=str(i),
                    source="book",
                    branches=[dict(judge=dict(child_cp=v)) for v in vals],
                )
            )
        source = d.save(store, "pairs.json.gz", d.packed(rows))
        corpus = d.save(
            store, "corpus.json", encode(dict(pairs_data=source, fit_yield=True))
        )
        repeat = [
            (i, [dict(kind="finite", child_cp=0), dict(kind="finite", child_cp=100)])
            for i in (15, 31)
        ]
        repeat.append((47, [dict(kind="incomplete")] * 2))
        d.save(
            store,
            "repeat-00.json.gz",
            d.packed(dict(corpus=corpus["sha256"], values=repeat)),
        )
        result = labels.reliability(
            store, dict(input_sha256=corpus["sha256"], repeat_tasks=1)
        )
        self.assertFalse(result["fit"])
        self.assertEqual(result["groups"]["material-all"]["mean"], 1)
        self.assertEqual(result["groups"]["tied-all"]["mean"], 0)
        self.assertLess(result["material_lower_95"], 0.5)

    def test_selection_admits_distinct_negative_proxy(self):
        panel = [
            dict(family=str(i), source="book" if i < 243 else "legal")
            for i in range(512)
        ]
        fits = {
            "a": dict(best_loss=0.691, arm="ranking"),
            "b": dict(best_loss=0.690, arm="pointwise"),
        }
        observations = [
            dict(
                family=r["family"],
                moves={
                    k: dict(
                        move="m2" if k != "b" and k != d.CANDIDATE and i < 16 else "m1"
                    )
                    for k in (d.CANDIDATE, "a", "b")
                },
                judgments={"m1": dict(value=0.6), "m2": dict(value=0.4)},
            )
            for i, r in enumerate(panel)
        ]
        result = selection.choose(fits, panel, observations)
        self.assertEqual(result["selected"], "a")
        self.assertLess(result["arms"]["a"]["comparison"]["mean"], 0)
        for i in range(16):
            observations[i]["moves"]["b"]["move"] = "m2"
        self.assertEqual(selection.choose(fits, panel, observations)["selected"], "b")

    def test_save_generation_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            baseline = dict(
                status="baseline",
                engine_revision="a" * 40,
                parent_generation=None,
                candidate_generation=None,
                model=None,
                datasets=[],
                match=None,
                settings={},
            )
            parent = lifecycle.save_generation(path, baseline, b"engine")
            spec = dict(
                datasets=["b" * 64],
                config=dict(parent_generation=parent),
                parent=d.MODEL,
            )
            model, export = lifecycle.save_model(
                path, network.export(network.Network(64)), spec, {}
            )
            record = baseline | dict(
                status="candidate",
                parent_generation=parent,
                datasets=spec["datasets"],
                model=dict(sha256=model, export_id=export),
            )
            gen = lifecycle.save_generation(path, record)
            self.assertEqual(lifecycle.read_generation(path, gen), record)
