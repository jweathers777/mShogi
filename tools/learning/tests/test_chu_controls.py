"""Matched optimizer work, family balance and sealed-decision regressions."""

from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import torch

from tools.learning import chu_template as chu, template
from tools.learning.campaign import objects
from tools.learning.campaigns import (
    msh1355 as study,
    msh1355_controls as controls,
    msh1355_panels as panels,
    msh1355_training as t,
)
from tools.learning.tests.test_lifecycle import MemoryStore


class ChuControls(unittest.TestCase):
    def test_float_and_integer_sibling_ties_share_the_same_children(self):
        torch.manual_seed(4)
        net = chu.make(4)
        board = [0] * 144
        board[10], board[135] = 2, 42
        children = [
            dict(
                action={'promote': False, 'route': [[i, 1]]},
                victims=0,
                board=board,
                side=1,
                outcome=None,
                reply_mobility=10,
                double_capture_replies=0,
                reply_royal_threat=False,
            )
            for i in (1, 2)
        ]
        root = dict(
            info=dict(children=children),
            family=1,
            phase='middle',
            reference=children[0]['action'],
            recorded=children[1]['action'],
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.nnue'
            path.write_bytes(template.export(net))
            (row,) = panels.siblings(path, [root], net)
        self.assertEqual((row['reference_rank'], row['float_reference_rank']), (1, 1))
        self.assertEqual((row['tied_at_reference'], row['float_tied_at_reference']), (2, 2))
        self.assertEqual(row['reference_order_changes'], 0)

    def test_padding_and_mid_epoch_resume_match_pilot_order(self):
        rows = np.zeros(1700, chu.DTYPE)
        rows['game'] = np.arange(len(rows))
        parts = t.Batches(rows, t.arm())
        for step in (0, 1, 2, 7):
            epoch, i = divmod(step, 2)
            order = np.resize(np.random.default_rng([1352, epoch]).permutation(len(rows)), 2048)
            expected = np.sort(order[i * 1024 : (i + 1) * 1024])
            np.testing.assert_array_equal(parts.batch(step)['game'], expected)

    def test_family_balancing_removes_game_length_weight(self):
        rows = np.zeros(4100, chu.DTYPE)
        rows['line'][50:] = 1
        sampler = t.Batches(rows, t.arm(source='balanced'))
        choices = np.concatenate([sampler.batch(i)['line'] for i in range(10)])
        self.assertLess(abs(choices.mean() - 0.5), 0.03)

    def test_all_declared_contrasts_fit_and_resume_with_common_metrics(self):
        torch.set_num_threads(1)
        rows = np.zeros(8, chu.DTYPE)
        rows['board'][:, 10] = 1
        rows['board'][:, 20] = 11
        rows['board'][:, 100] = 52
        rows['line'] = np.arange(8)
        rows['result'] = np.arange(8) % 3
        rows['score'] = np.arange(8) * 200 - 500
        ref = dict(key='full', sha256='a' * 64)
        data = SimpleNamespace(
            full_fit=dict(requested_config=dict(feature_map=chu.PIECE_SQUARE), shards=ref),
            training=lambda source: rows,
            internal_panel=rows,
            pilot_panel=rows,
        )
        with tempfile.TemporaryDirectory() as tmp, patch.object(t, 'BLOCK', 1), patch.object(
            t.stack, 'native_parity', return_value=449
        ):
            work = Path(tmp)
            store = MemoryStore()
            for change in t.COMPONENTS:
                spec = t.arm(width=4, change=change)
                result = t.fit_arm(store, data, spec, work)
                self.assertEqual([v['updates'] for v in result['curve']], [1, 2, 4])
                root = 'controls/fits/' + t.arm_id(spec)
                step = objects.get(store, root + '/step-0000004.json')
                self.assertEqual(step['native_parity'], 449)
                self.assertEqual(step['held']['n'], 8)
                self.assertIn('components', step)
                del store[root + '/curve.json']
                del store[root + '/step-0000004.json']
                with patch.object(torch.optim.Adam, 'step', side_effect=AssertionError('repeated update')):
                    resumed = t.fit_arm(store, data, spec, work)
                self.assertEqual(result, resumed)

    def test_conditional_screen_is_funded_and_replayed_with_bounds(self):
        p = controls.plan(study.PILOT_IMAGE, {}, 1.288661)
        self.assertLess(p['spent_usd'] + sum(s['reserve_usd'] for s in p['stages']), 20)
        self.assertEqual(p['stages'][-2]['continue_if'][0]['equals'], {'play': True})
        self.assertEqual(p['stages'][-1]['settings']['tasks'], 4)
        store, evidence = MemoryStore(), MemoryStore()
        objects.save(
            store, 'banks/development-60+0.6.json', {'openings': [dict(family=str(i)) for i in range(16)]}
        )
        for i in range(16):
            for label in ('pilot', 'candidate'):
                for swap in range(2):
                    score = 0.5 if label == 'candidate' and i == 0 else 0
                    if label == 'candidate' and i == 1 and swap == 0:
                        score = None
                    objects.save(
                        evidence,
                        f'screen/{label}/{i:03d}/swap-{swap}.result.json',
                        dict(
                            family=str(i),
                            number=i,
                            swapped=bool(swap),
                            score=score,
                            seconds=1,
                            depth_by_side_phase={f'{swap}/3/7': 2, f'{1-swap}/3/8': 1},
                        ),
                    )
        summary = controls.screen_report(store, evidence)
        self.assertEqual(summary['candidate_pair_bounds'][:2], [[0.5, 0.5], [0, 0.5]])
        self.assertEqual(len(summary['complete_paired_families']), 15)
        self.assertEqual(summary['depth']['candidate'], {'entrant/3/7': 64, 'classical/3/8': 32})
