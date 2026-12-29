"""Simulate the complete costed sequence, including both stops and immutable family scores."""

from pathlib import Path
import unittest
from unittest.mock import patch

from tools.experiments.core import encode
from tools.learning.campaign import objects, sequence
from tools.learning.campaigns import msh13512_campaign as campaign, msh13512 as fit
from tools.learning.campaigns import msh2922 as transfer
from tools.learning.tests.test_sequence import Store


class ArchiveRefitCampaign(unittest.TestCase):
    def setUp(self):
        self.store, self.evidence = Store(), Store()
        self.plan = campaign.plan(
            'img@sha256:' + '1' * 64,
            dict(
                project='mshogi',
                region='us-central1',
                machine_type='c3-standard-4',
                service_account='worker@mshogi.iam.gserviceaccount.com',
            ),
            0.22,
        )
        self.submitted = []
        self.offline_pass = True
        self.direct_win = True
        self.elapsed = 100
        self.addCleanup(patch.stopall)
        patch.object(
            sequence.gcp,
            'GCSStore',
            side_effect=lambda uri: self.store if uri == campaign.STORE else self.evidence,
        ).start()
        patch.object(sequence.jobs, 'submit', side_effect=self.submit).start()
        patch.object(
            sequence,
            'clean',
            side_effect=lambda *a, **k: dict(
                verified_absent=True,
                remaining_vms=[],
                remaining_jobs=[],
                remaining_disks=[],
                owned_job={'createTime': '1970-01-01T00:00:00Z'},
                at_epoch=self.elapsed,
            ),
        ).start()

    def submit(self, program, name, cfg, cloud, **unused):
        self.submitted.append(name)
        bank = [dict(family=f'new-{n}') for n in range(72)]
        if cfg['operation'] == 'prepare':
            objects.save(self.store, 'banks/playing.json.gz', bank)
            for s in fit.SEEDS:
                objects.save(self.store, f'fits/{s}/{campaign.PRIMARY}/result.json.gz', dict(model=str(s)))
        elif cfg['operation'] == 'offline':
            objects.save(self.store, 'offline-decision.json', dict(play=self.offline_pass))
        for index in range(cfg['tasks']):
            if cfg['operation'] == 'play':
                series = cfg['series']
                block = cfg['first_task'] + index
                seed = fit.SEEDS[block % 2]
                first = (48 if series == 'classical' else 0) + 8 * (block // 2)
                games = [
                    dict(
                        candidate=str(seed),
                        opponent=transfer.CHU_ID if series == 'finalist' else campaign.CLASSICAL,
                        number=n,
                        family=bank[n]['family'],
                        swap=s,
                        score=int(self.direct_win and n % 4 != 3),
                    )
                    for n in range(first, first + 8)
                    for s in (0, 1)
                ]
                objects.save(self.store, f'scores/{series}/{seed}/{first:03d}.json', games)
            if cfg['operation'] == 'reduce':
                campaign.game_report(self.store, cfg, None, index)
            self.evidence.put(f'jobs/{name}/task-{index:05d}.json', encode(dict(ok=True)))
        return dict(state='SUCCEEDED')

    def test_completed_sequence_and_reentry(self):
        report = sequence.run(campaign, self.plan)
        self.assertEqual(report['outcome'], 'complete')
        self.assertTrue(objects.get(self.store, 'classical-decision.json')['recommend_confirmation'])
        self.assertEqual(len([k for k in self.store if k.startswith('scores/')]), 18)
        count = len(self.submitted)
        self.assertEqual(sequence.run(campaign, self.plan)['outcome'], 'complete')
        self.assertEqual(len(self.submitted), count)

    def test_offline_futility_stops_before_play(self):
        self.offline_pass = False
        report = sequence.run(campaign, self.plan)
        self.assertEqual(report['outcome'], 'review')
        self.assertEqual(len(self.submitted), 3)

    def test_playing_stop_preserves_all_direct_games(self):
        self.direct_win = False
        self.assertEqual(sequence.run(campaign, self.plan)['outcome'], 'review')
        self.assertEqual(len([k for k in self.store if k.startswith('scores/')]), 12)
        self.assertFalse(any('classical' in s for s in self.submitted))

    def test_cap_counts_whole_deadline_and_active_reservations(self):
        self.plan['active_usd'] = 45
        self.elapsed = 1800
        result = sequence.run(campaign, self.plan)
        self.assertEqual(result['outcome'], 'budget')
        self.assertLessEqual(result['spent_usd'] + result['active_usd'], 50)
        self.assertGreater(result['spent_usd'] + result['active_usd'] + result['next_reserve_usd'], 50)
        self.assertNotIn(result['next_job'], self.submitted)

    def test_bank_excludes_previous_and_duplicate_endpoints(self):
        rows = [dict(family=str(n)) for n in [0, 1, 1, 2, *range(3, 76)]]
        bank = campaign.eligible(rows, {'0', '2'})
        self.assertEqual([x['family'] for x in bank], ['1', *[str(n) for n in range(3, 74)]])
        with self.assertRaises(ValueError):
            campaign.eligible(rows[:72], {'0', '2'})

    def test_reduction_refuses_incomplete_or_wrong_family(self):
        sequence.run(campaign, self.plan)
        args = dict(series='finalist')
        key = f'scores/finalist/{fit.SEEDS[0]}/000.json'
        games = objects.get(self.store, key)
        self.store[key] = encode(games[:-1])
        with self.assertRaisesRegex(ValueError, 'match slots'):
            campaign.game_report(self.store, args, Path('.'), 0)
        games[0]['family'] = 'unreserved'
        self.store[key] = encode(games)
        with self.assertRaisesRegex(ValueError, 'identities'):
            campaign.game_report(self.store, args, None, 0)

    def test_slow_games_forecast_cost_once_and_preserve_scope(self):
        play = [s for s in self.plan['stages'] if s['settings']['operation'] == 'play'][0]
        before = self.plan['stages'].index(play)
        report = dict(
            spent_usd=45,
            active_usd=0,
            completed=[
                dict(job=s['job'], charged_usd=0.01, continue_approved=True)
                for s in self.plan['stages'][:before]
            ],
        )
        report['completed'].append(dict(job=play['job'], charged_usd=3, continue_approved=True))
        with patch.object(campaign.sys, 'platform', 'linux'), patch('builtins.print') as notice:
            campaign.on_checkpoint(self.store, self.plan, report)
            campaign.on_checkpoint(self.store, self.plan, report)
        self.assertEqual(notice.call_count, 2)
        warning = objects.get(self.store, 'forecast-warning.json')
        self.assertGreater(warning['projected_total_usd'], 50)
        self.assertLess(warning['affordable_remaining_pairs'], warning['remaining_pairs'])

    def test_reservation_reads_each_historical_role(self):
        from tools.experiments.core import digest
        from tools.learning import chu_template as chu
        from tools.learning.campaigns import msh1352 as pilot, msh1355_panels as panels
        import numpy as np

        old = self.evidence
        cells = np.zeros(1, chu.DTYPE)
        cells['board'][0, 12] = 1
        panel_id = digest(chu.keys(cells)[0].tobytes())
        fixture = dict(board=cells['board'][0].tolist(), side=0)
        catalog = [
            dict(family=f, record=f)
            for f in [
                'screen',
                'suite',
                'finalist',
                'deep',
                'full',
                'validation',
                panel_id,
                *[f'new-{n}' for n in range(72)],
            ]
        ]
        raw = encode(dict(family='screen'))
        old.put('old-bank', raw)
        refs = objects.save(old, 'reserved', ['suite'])
        objects.save(
            old,
            'banks/reservation.json',
            dict(openings=dict(key='old-bank', sha256=digest(raw)), protected=refs),
        )
        objects.save(old, 'banks/development-60+0.6.json', dict(openings=[dict(family='finalist')]))
        for role in ('deep', 'full', 'validation'):
            paths = objects.save(old, role, [dict(keys=[role])])
            objects.save(old, f'datasets/{role}/manifest.json', dict(raw_parts=[dict(paths=paths)]))
        for key in (panels.DEV_PANEL, panels.CONFIRM_PANEL):
            objects.save(old, key, dict(roots=[dict(info=dict(fixture, children=[fixture]))]))
        with patch.object(
            campaign.subprocess, 'check_output', return_value=b''.join(map(encode, catalog))
        ), patch.object(pilot, 'replay', side_effect=lambda r: [dict(key=r['record'])]):
            picked = campaign.reserve_bank()
        self.assertEqual([r['family'] for r in picked], [f'new-{n}' for n in range(72)])

    def test_only_one_worker_fits_inside_a_reserved_group(self):
        self.plan['spent_usd'] = 46.9
        # The 6-fit reservation fits. Three preparatory jobs cost 0.047.
        # The first four playing workers would require 3.34, a single needs 0.834.
        summary = campaign.bounded_run(campaign, self.plan)
        self.assertIn('initial_plan', summary)
        self.assertIn('-singles/', summary['plan'] + '/')
        self.assertTrue(any('-s0' in job for job in self.submitted))
        self.assertEqual(len([k for k in self.store if k.startswith('scores/')]), 18)
