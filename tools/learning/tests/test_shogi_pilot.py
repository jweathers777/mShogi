"""Standard Shogi feature identities, reserved roots and clock stops."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from tools.experiments.core import encode
from tools.learning import shogi_template as shogi
from tools.learning.campaign import matches, shogi_matches
from tools.learning.campaigns import msh1351


class Store(dict):
    def put(self, key, value):
        self[key] = value
        return True


class PilotTests(unittest.TestCase):
    def test_promoted_piece_and_hand_phase_and_rotation(self):
        rows = np.concatenate([shogi.from_sfen(s) for s in shogi.FIXTURES])
        rows, phase = shogi.inputs(rows, shogi.PIECE_SQUARE, 8)
        self.assertEqual(phase.tolist(), [0, 5, 3, 7])
        self.assertTrue(np.all((rows >= 0) & (rows <= shogi.INPUTS)))
        a = shogi.from_sfen('4k4/9/9/9/3+P5/9/9/9/4K4 b 2Pn 1')
        b = shogi.from_sfen('4k4/9/9/9/5+p3/9/9/9/4K4 w N2p 1')
        np.testing.assert_equal(shogi.keys(a), shogi.keys(b))
        self.assertFalse(np.array_equal(shogi.keys(a), shogi.keys(shogi.from_sfen(
            '4k4/9/9/9/3+P5/9/9/9/4K4 b Pn 1'))))

    def test_catalog_has_one_parseable_row_per_family(self):
        store = Store()
        source = [dict(family=str(i), moves=[]) for i in range(3)]
        with patch.object(msh1351.subprocess, 'check_output', return_value=b''.join(map(encode, source)).decode()):
            msh1351.reserve(store, dict(training_families=2, screen_families=1, seed=1), None, 0)
        self.assertEqual([json.loads(r) for r in store['banks/training.jsonl'].splitlines()], source[1:])

    def test_unscored_clock_and_watchdog_require_review(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / 'engine'
            exe.write_bytes(b'engine')
            player = dict(path=str(exe), model_path=None, model_identity=shogi_matches.CLASSICAL)
            cfg = dict(engines=[player, player])
            identities = [dict(executable=dict(sha256=matches.file_hash(exe)), model=None,
                               model_identity=shogi_matches.CLASSICAL)] * 2
            report = dict(config=cfg, identities=identities, traffic_complete=True, failure=None,
                          processes=[], engine_score=None, conclusion=None,
                          traffic=[dict(engine=i, direction='response',
                                        text=f'info string ShogiEvaluator {shogi_matches.CLASSICAL}') for i in (0, 1)])
            clock = shogi_matches.inspect(dict(report, stop='clock_exhausted'), cfg)
            self.assertTrue(clock['flag_review'])
            self.assertIsNone(clock['score'])
            watchdog = shogi_matches.inspect(dict(report, stop='time_limit'), cfg)
            self.assertTrue(watchdog['issues'])
            self.assertIsNone(watchdog['score'])
