"""Known Chu identities, rotations and validation failures."""

import unittest
import numpy as np
from tools.learning import chu_template as chu, shards


class ChuInputs(unittest.TestCase):
    def test_origins_royals_and_lion_rights_remain_distinct(self):
        rows = np.zeros(2, chu.DTYPE)
        # Pawn, promoted Pawn, Gold, King, Prince, Lion, promoted Kirin, both protected Lions.
        codes = np.array([1, 22, 7, 11, 31, 20, 32, 40, 41], dtype=np.uint8)
        rows['board'][0, : len(codes)] = codes
        rows['board'][1, ::-1][: len(codes)] = codes + 41
        rows['side'][1] = 1
        self.assertEqual(shards.keys(rows)[0], shards.keys(rows)[1])
        features, phase = shards.inputs(rows, chu.PIECE_SQUARE, 8)
        expected = (codes.astype(np.int64) - 1) * 144 + np.arange(len(codes))
        for i in range(2):
            np.testing.assert_array_equal(np.sort(features[i, 0, : len(codes)]), np.sort(expected))
        self.assertEqual(phase.tolist(), [0, 0])
        rows['board'][0, 0] = 40
        self.assertNotEqual(shards.keys(rows)[0], shards.keys(rows)[1])

    def test_92_pieces_and_invalid_packed_cells(self):
        rows = np.zeros(1, chu.DTYPE)
        rows['board'][0, :92] = 1
        features, buckets = shards.inputs(rows, chu.PIECE_SQUARE, 8)
        self.assertEqual(features.shape, (1, 2, 92))
        self.assertEqual(buckets.item(), 7)
        for square, code in ((92, 1), (0, 83)):
            broken = rows.copy()
            broken['board'][0, square] = code
            with self.assertRaises(ValueError):
                shards.inputs(broken, chu.PIECE_SQUARE, 8)


class ChuRecovery(unittest.TestCase):
    def test_training_cannot_wrap_to_screen(self):
        from tools.learning.campaigns import msh1352 as pilot
        from tools.learning.tests.test_lifecycle import MemoryStore
        from tools.learning.campaign import objects

        store = MemoryStore()
        ref = dict(key='openings', sha256='a' * 64)
        objects.save(
            store,
            'banks/reservation.json',
            dict(training=[160, 6200], validation=[128, 160], screen=[0, 128], openings=ref),
        )
        for first in (0, 150, 6190, 6200):
            cfg = dict(first_game=first, games_per_task=16, openings=ref, role='training')
            with self.assertRaisesRegex(ValueError, 'reserved'):
                pilot.generate(store, cfg, None, 0)

    def test_final_fit_checkpoint_resumes_before_export_publication(self):
        import struct
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from tools.learning.campaigns import msh1352 as pilot
        from tools.learning.campaign import objects
        from tools.learning.tests.test_lifecycle import MemoryStore
        from tools.experiments.core import encode, digest

        store = MemoryStore()
        refs = {}
        for role, line in [('shards', 3), ('validation_shards', 1)]:
            records = np.zeros(3, chu.DTYPE)
            records['board'][:, line] = [1, 2, 3]
            records['line'] = records['game'] = line
            header = dict(
                profile=chu.PROFILE,
                packing=chu.PACKING,
                record_bytes=chu.DTYPE.itemsize,
                positions=3,
                games=[line, line + 1],
                counts={},
                nodes=2000,
                random_plies=0,
                seed=1,
                max_plies=2000,
                openings=10,
                evaluator='classical',
            )
            meta = encode(header)
            data = struct.pack('<8sII', shards.MAGIC, shards.VERSION, len(meta)) + meta + records.tobytes()
            store.put(role, data)
            refs[role] = objects.save(
                store, role + '-manifest', dict(parts=[dict(key=role, sha256=digest(data))])
            )
        cfg = dict(
            name='toy',
            config=dict(width=4, threads=1, batch_size=2, fixed_updates=3, feature_map=chu.PIECE_SQUARE),
            **refs,
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('first', 'second', 'third'):
                (root / name).mkdir()
            with patch.object(pilot.stack, 'native_parity', side_effect=RuntimeError('power outage')):
                with self.assertRaisesRegex(RuntimeError, 'power outage'):
                    pilot.fit(store, cfg, root / 'first', 0)
            with (
                patch.object(pilot.stack, 'native_parity', return_value=449),
                patch.object(pilot, 'peak_kib', return_value=1024),
            ):
                ref = pilot.fit(store, cfg, root / 'second', 0)
            with patch.object(pilot.fitting, 'fit', side_effect=AssertionError('trained again')):
                self.assertEqual(pilot.fit(store, cfg, root / 'third', 0), ref)
            report = objects.fetch(store, ref)
            self.assertEqual(report['report']['selected']['updates'], 3)

    def test_existing_reports_replay_without_play_after_partial_publication(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from tools.learning.campaigns import msh1352 as pilot
        from tools.learning.campaign import objects
        from tools.learning.tests.test_lifecycle import MemoryStore
        from tools.experiments.core import encode, digest

        store, evidence = MemoryStore(), MemoryStore()
        bank = b''.join(encode(dict(family=str(i), record={'id': i})) for i in range(8))
        store.put('bank', bank)
        store.put('model', b'model')
        cfg = dict(
            first=0,
            model=dict(key='model', sha256=digest(b'model')),
            name='test',
            reservation=objects.save(
                store, 'reservation', dict(screen=[0, 8], openings=dict(key='bank', sha256=digest(bank)))
            ),
        )

        def play(*args, input, **kwargs):
            return encode(dict(settings=json.loads(input), turns=[], elapsed_ms=1000, stop='ply_limit'))

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            pilot.matches, 'physical_cpus', return_value=[0, 2]
        ), patch.object(pilot.jobs.gcp, 'GCSStore', return_value=evidence), patch.object(
            pilot.subprocess, 'run'
        ) as verify:
            with patch.object(pilot.subprocess, 'check_output', side_effect=play) as played:
                first = pilot.screen(store, cfg, Path(tmp), 0)
                self.assertEqual(played.call_count, 16)
            del evidence['screen/test/002/swap-0.result.json']
            with patch.object(
                pilot.subprocess,
                'check_output',
                side_effect=AssertionError('replayed game was played again'),
            ):
                second = pilot.screen(store, cfg, Path(tmp), 0)
            self.assertEqual(first, second)
            self.assertEqual(verify.call_count, 32)


class ChuReporting(unittest.TestCase):
    def test_partial_pair_keeps_its_verified_game_in_sensitivity_bounds(self):
        from tools.learning.campaigns.msh1352_report import screen_report

        families = [str(n) for n in range(128)]

        def games(name, score):
            return [
                dict(
                    number=n,
                    family=f,
                    swapped=swap,
                    model=name,
                    score=score,
                    stop='conclusion',
                    depth_by_side_phase={'0/5/3': 1},
                )
                for n, f in enumerate(families)
                for swap in (False, True)
            ]

        runs = {name: games(name, score) for name, score in (('half', 0), ('full', 1), ('deep', 0.5))}
        runs['full'][0].update(score=None, stop='ply_limit')
        result = screen_report(runs, families)
        full = result['candidates']['full']
        self.assertEqual(full['pairs'], 127)
        self.assertEqual(full['missing_bounds'], [255 / 256, 1])
        self.assertEqual(full['missing_game_causes'], {'ply_limit': 1})
        self.assertEqual(result['contrasts']['full_minus_half']['missing_bounds'], [255 / 256, 1])
        self.assertEqual(result['contrasts']['deep_minus_full']['missing_bounds'], [-0.5, 0.5 - 255 / 256])
        self.assertTrue(result['shallow_scale_supported'])
        self.assertFalse(result['deeper_supplier_supported'])
        runs['half'].pop()
        with self.assertRaisesRegex(ValueError, 'missing'):
            screen_report(runs, families)

    def test_native_rss_distinguishes_small_and_large_processes(self):
        import json
        import os
        import subprocess
        import sys
        from tools.learning import probe_rss

        if not hasattr(os, 'wait4'):
            self.skipTest('the Chu throughput machines use POSIX resource accounting')
        sizes = []
        for mib in (0, 32):
            program = f"buffer = bytearray({mib} * 1024**2)\nfor i in range(0, len(buffer), 4096): buffer[i] = 1\nprint('{{}}')"
            out = subprocess.check_output(
                [sys.executable, probe_rss.__file__, sys.executable, '-S', '-c', program]
            )
            sizes.append(json.loads(out)['peak_rss_kib'])
        self.assertGreater(sizes[1] - sizes[0], 16 * 1024)
