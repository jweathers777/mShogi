"""Research controls that would silently bias the Chu width study or its paired judge."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.learning.campaigns import msh1355 as study, msh1355_losses as losses, msh1355_width as width
from tools.learning.campaign import objects
from tools.learning.tests.test_lifecycle import MemoryStore


class ChuStudy(unittest.TestCase):
    def test_resume_restores_published_terminal_result_without_cloud_dispatch(self):
        store = MemoryStore()
        name = 'msh1355-controls-v1'
        revision = 'a' * 40
        summary = dict(outcome='complete', wall_seconds=123.4)
        objects.save(store, f'sequences/{name}/controller-summary-{revision}.json', summary)
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder), patch.object(
            study.gcp, 'GCSStore', return_value=store
        ), patch.object(study, 'build', side_effect=AssertionError('unexpected build')), contextlib.redirect_stdout(io.StringIO()):
            study.run(revision, controls=True)
            self.assertEqual(json.loads((Path('runs/MSH-135.5') / name / 'outcome.json').read_bytes()), summary)

    def test_child_scores_have_original_mover_sign_and_must_exceed_player_work(self):
        def judge(record, depth, nodes, side):
            self.assertEqual(side, 'gote')
            return dict(kind='choice', telemetry=dict(score=record, completed_depth=7, nodes=1000))

        children = [dict(root=dict(record=80)), dict(root=dict(record=-40))]
        with patch.object(losses, 'judge', side_effect=judge):
            result = losses.two_children(children, 7, 1000, 'sente')
        self.assertEqual(result['mover_scores'], [-80, 40])
        self.assertEqual(result['advantage'], 120)
        self.assertTrue(losses.sufficient(result, depth=7, original=999))
        self.assertFalse(losses.sufficient(result, original=1000))
        self.assertFalse(losses.sufficient(result, depth=8))

    def test_wide_checkpoint_round_trip_detects_a_changed_chunk(self):
        store = MemoryStore()
        with tempfile.TemporaryDirectory() as folder, patch.object(width, 'PART_BYTES', 4):
            path = Path(folder)
            (path / 'latest.pt').write_bytes(b'optimizerstate')
            (path / 'x.nnue').write_bytes(b'nnue')
            ref = width.checkpoint(store, 'fits/width-1024', path, dict(updates=15625, model='x.nnue'))
            dest = path / 'restore'
            dest.mkdir()
            width.restore(store, ref, dest)
            self.assertEqual((dest / 'latest.pt').read_bytes(), b'optimizerstate')
            self.assertEqual((dest / 'x.nnue').read_bytes(), b'nnue')
            store[next(k for k in store if k.startswith('checkpoint-parts/'))] = b'xxxx'
            with self.assertRaisesRegex(ValueError, 'wrong content'):
                width.restore(store, ref, dest)

    def test_sample_and_stage_reservations_fit_the_approved_cap(self):
        self.assertEqual(study.FAMILIES, (0, 18, 36, 54, 73, 91, 109, 127))
        cfg = study.plan(study.PILOT_IMAGE, {}, 'msh1355-test')
        self.assertEqual([s['settings']['operation'] for s in cfg['stages']], ['audit', 'losses', 'widths'])
        self.assertLess(sum(s['reserve_usd'] for s in cfg['stages']) + cfg['spent_usd'], 20)
        self.assertTrue(all(s['cloud']['max_retries'] == 0 for s in cfg['stages']))
