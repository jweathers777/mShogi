import copy
import gzip
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.experiments.core import decode, digest, encode
from tools.learning.bootstrap import (
    audit,
    batch,
    decision,
    fitting,
    formal,
    generation,
    matches,
    performance,
)
from tools.learning.tests.test_training import MemoryStore


class Evidence(MemoryStore):
    def exists(self, key):
        return key in self


def pair(i, score):
    halves = {0: [0, 0], 0.25: [0, 0.5], 0.5: [0, 1], 0.75: [0.5, 1], 1: [1, 1], None: [None, 1]}
    return dict(
        configuration_sha256='series-id',
        i=i,
        opening=f'book-{i}',
        family=f'family-{i}',
        scores=halves[score],
        pair_score=score,
    )


class BootstrapTests(unittest.TestCase):
    def test_strata_are_nested_and_balanced_within_source(self):
        starts = [dict(id=str(n)) for n in range(128)]
        selected = generation.play_limits(starts)
        self.assertEqual(generation.play_limits(starts[:64]), {i for i in selected if i < 64})
        for i in range(0, len(starts), 8):
            group = sorted(j % 2 for j in selected if i <= j < i + 8)
            self.assertEqual(group, [0, 1])

    def test_uncertainty_averages_each_family_once(self):
        value = audit.cluster([('a', 1)] * 10 + [('b', 0)])
        self.assertEqual(
            (value['mean'], value['se'], value['n'], value['families']), (0.5, 0.5, 11, 2)
        )

    def test_rank_uses_common_pairs_and_paired_uncertainty(self):
        first = [pair(i, s) for i, s in enumerate([1, 0.5, None, 1])]
        second = [pair(i, s) for i, s in enumerate([1, 0.5, 0, 0.75])]
        result = decision.rank({'a': first, 'b': second}, {'a': 2, 'b': 3})
        self.assertEqual(result['common'], 3)
        self.assertEqual(result['selected'], 'b')
        self.assertTrue(result['enters_qualification'])
        self.assertEqual(result['estimates']['a']['unscored_pairs'], 1)

    def test_observer_waits_for_exact_prefix_and_ignores_overshoot(self):
        store = Evidence()
        rows = [pair(i, 1 if i < 31 else 0) for i in range(40)]
        rows[0] = pair(0, None)
        for row in rows[1:]:
            store[f'matches/series/name/{row["i"]:05}/pair.json'] = encode(row)
        openings = [dict(id=row['opening'], family=row['family']) for row in rows]
        observer = formal.Observer(store, 'series', 'name', openings, 40, 'series-id')
        self.assertFalse(observer.advance())
        self.assertEqual(observer.next, 0)
        store['matches/series/name/00000/pair.json'] = encode(rows[0])
        self.assertTrue(observer.advance())
        result = decision.formal_prefix(rows)
        stop = decode(store['matches/series/stop.json'])
        self.assertEqual(
            (stop['decision'], stop['prefix'], stop['pentanomial']),
            ('H1', 31, result['pentanomial']),
        )
        self.assertEqual((result['overshoot'], result['unscored_pairs']), (9, 1))

    def test_formal_stop_matches_the_first_boundary_or_the_maximum(self):
        rows = [pair(i, 0.5) for i in range(40)]
        result = decision.formal_prefix(rows)
        self.assertEqual(formal.verify_stop(rows, result, 40)['prefix'], 40)
        with self.assertRaisesRegex(ValueError, 'no formal boundary'):
            formal.verify_stop(rows, result, 41)
        for field in ('prefix', 'llr', 'lower', 'upper'):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'differs'):
                formal.verify_stop(rows, dict(result, **{field: result[field] + 1}), 40)
        winning = [pair(i, 1) for i in range(40)]
        late = dict(decision.formal_prefix(winning), prefix=31)
        with self.assertRaisesRegex(ValueError, 'differs'):
            formal.verify_stop(winning[:31], late, 40)

    def test_resumed_flag_requires_the_same_report_review(self):
        store = Evidence()
        original = dict(score=0, issues=[], flag_review=True, report_sha256='a' * 64)
        with self.assertRaisesRegex(ValueError, 'inspect'):
            matches.validated(store, 'test', original)
        store['test/technical-review.json'] = encode(
            dict(report_sha256='b' * 64, disposition='genuine-clock-loss', reason='verified')
        )
        with self.assertRaisesRegex(ValueError, 'disposition'):
            matches.validated(store, 'test', original)
        store['test/technical-review.json'] = encode(
            dict(report_sha256='a' * 64, disposition='unscored', reason='technical cause')
        )
        self.assertIsNone(matches.validated(store, 'test', original)['score'])

    def test_child_diagnostics_reuse_density_and_measure_the_actual_export(self):
        store, evidence = Evidence(), Evidence()
        store['development/base.json'] = encode(
            dict(
                selected='winner',
                enters_qualification=False,
                research_decision={'action': 'stronger-trajectories'},
            )
        )
        store['clock-density.json'] = encode({'slots': 2})
        cfg = dict(extension_series='base', image='pinned-image', openings_sha256='catalog')
        with (
            patch.object(
                matches, 'stage_players', return_value=[{'model_identity': 'child'}, {}]
            ) as stage,
            patch.object(matches, 'physical_cpus', return_value=[1, 3]),
            patch.object(generation, 'load_catalog', return_value={'performance': []}),
            patch.object(performance, 'integer_parity', return_value={'model': 'child'}),
            patch.object(performance, 'diagnostics', return_value={'avoided': 4}),
            patch.object(
                performance, 'bench', side_effect=lambda player, root, cpu, work: root['id']
            ),
        ):
            performance.verify_child(store, cfg, Path('.'), evidence)
            stage.assert_called_once_with(store, Path('.'), 'winner-extension')
            key = 'diagnostics/winner-extension/performance.json'
            record = decode(evidence[key])
            candidate, classical = record['fixed_work']['2']
            self.assertTrue(candidate)
            self.assertCountEqual(candidate, classical)
            self.assertEqual(len(candidate), 2 * len(set(candidate)))
            self.assertEqual((record['slots'], record['parity']['model']), (2, 'child'))
            self.assertEqual(performance.verify_child(store, cfg, Path('.'), evidence), record)
            with self.assertRaisesRegex(ValueError, 'different model or configuration'):
                performance.verify_child(store, cfg | {'openings_sha256': 'changed'}, Path('.'), evidence)
        self.assertEqual(decode(store['clock-density.json']), {'slots': 2})

    def test_batch_count_uses_declared_distribution_not_a_second_independent_stride(self):
        for op, settings, wrong in [
            ('generate', {'tasks': 8}, 4),
            ('audit', {'tasks': 8}, 16),
            ('performance', {'candidates': ['a', 'b']}, 1),
            ('audit-decision', {'tasks': 8}, 8),
            ('child-performance', {}, 2),
        ]:
            with self.assertRaisesRegex(ValueError, 'declares'):
                batch.specification(encode(dict(operation=op, **settings)), 'uri', {}, wrong)

    def test_game_and_cached_result_bind_opening_colors_clocks_and_model(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            executable = path / 'engine'
            executable.write_bytes(b'engine')
            player = dict(
                path=str(executable),
                model_path=None,
                model_identity='A',
                options=[],
                args=[],
                deterministic=True,
            )
            players = [player, dict(player, model_identity='B')]
            opening = dict(id='op', moves=['e2e4'], family='family')
            req = matches.config('bootstrap-op', opening, players, False)
            binding = matches.bind(req, opening, False, {})
            identities = [
                dict(
                    executable={'sha256': digest(b'engine')},
                    model=None,
                    model_identity=p['model_identity'],
                )
                for p in players
            ]
            for field, value in [
                (
                    'time_control',
                    {'increment': {'initial_ns': [2_000_000_000] * 2, 'increment_ns': 20_000_000}},
                ),
                ('openings', [dict(id='op', fen=None, moves=['d2d4'])]),
                ('engines', players[::-1]),
            ]:
                wrong = copy.deepcopy(req)
                wrong[field] = value
                with self.assertRaisesRegex(ValueError, 'configuration'):
                    matches.inspect(
                        dict(config=wrong, engine_identities=identities), req, False, None
                    )
            store = Evidence()
            store['k/result.json'] = encode(
                dict(request_sha256=binding, score=1, issues=[], flag_review=False)
            )
            self.assertEqual(
                matches.game(store, 'k', path, opening, players, False, 0, None, {})['score'], 1
            )
            for op, p, sw, limit in [
                (dict(opening, moves=['d2d4']), players, False, None),
                (opening, players, True, None),
                (opening, players, False, 50000),
                (opening, [dict(player, model_identity='C'), players[1]], False, None),
            ]:
                with self.assertRaisesRegex(ValueError, 'cached result'):
                    matches.game(store, 'k', path, op, p, sw, 0, limit, {})

    def test_failed_native_replay_can_be_reviewed_unscored_but_never_counted(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            exe = path / 'engine'
            exe.write_bytes(b'engine')
            player = dict(
                path=str(exe),
                model_path=None,
                model_identity='A',
                options=[],
                args=[],
                deterministic=True,
            )
            op = dict(id='op', moves=['e2e4'], family='fam')
            store = Evidence()
            store['k/attempts/1/report.json.gz'] = gzip.compress(b'bad native report')
            with patch.object(
                matches.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'replay')
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    matches.game(store, 'k', path, op, [player, player], False, 0, None, {})
            failed = store['k/attempts/1/failure.json']
            self.assertEqual(decode(failed)['report_sha256'], digest(b'bad native report'))
            review = dict(
                failure_sha256=digest(failed),
                disposition='retry-before-play',
                reason='invalid replay',
            )
            store['k/attempts/1/technical-review.json'] = encode(review)
            with self.assertRaisesRegex(ValueError, 'pre-play'):
                matches.game(store, 'k', path, op, [player, player], False, 0, None, {})
            store['k/attempts/1/technical-review.json'] = encode(
                dict(review, disposition='unscored')
            )
            result = matches.game(store, 'k', path, op, [player, player], False, 0, None, {})
            self.assertIsNone(result['score'])
            self.assertEqual(result['stop'], 'unscored_technical')

    def test_technical_attempt_can_retry_only_with_bound_preplay_evidence(self):
        store = Evidence()
        failure = encode(dict(request_sha256='requested', proven_before_play=True))
        store['game/attempts/1/failure.json'] = failure
        review = dict(
            failure_sha256=digest(failure),
            reason='binary never launched',
            disposition='retry-before-play',
        )
        store['game/attempts/1/technical-review.json'] = encode(review)
        self.assertEqual(
            matches.failed_attempt(store, 'game', 'requested', {}, False), ('game/attempts/2', None)
        )
        with self.assertRaisesRegex(ValueError, 'different match'):
            matches.failed_attempt(store, 'game', 'other', {}, False)

    def test_density_counts_admitted_pairs_and_includes_vm_startup(self):
        block = lambda seconds, pairs: dict(
            seconds=seconds, pairs=pairs, flags=0, depths=[[12], [12]]
        )
        nps = [[{'nps': 100}], [{'nps': 110}]]
        attempt = dict(
            worker_seconds=100,
            fixed_work={'1': nps, '2': nps},
            blocks={'1': [block(100, 2)], '2': [block(60, 2)]},
        )
        allocation = lambda seconds: [dict(seconds=seconds, job='msh555-test')]
        self.assertEqual(
            performance.density_evidence([attempt], allocation(110))['comparison']['recommended'], 2
        )
        self.assertEqual(
            performance.density_evidence([attempt], allocation(151))['comparison']['recommended'], 2
        )
        attempt['blocks']['2'][0]['pairs'] = 1
        self.assertEqual(
            performance.density_evidence([attempt], allocation(101))['comparison']['recommended'], 1
        )

    def test_history_and_limits_cannot_be_substituted_on_chunk_reuse(self):
        op = dict(id='op', family='family', moves=['e2e4'])
        limits = generation.settings(False, 131072)
        row = dict(
            index=0,
            opening_id='op',
            settings=limits,
            seed=int(digest(encode([555, 'op']))[:16], 16),
            source_sha256=generation.game_source('frozen', op, limits),
        )
        self.assertEqual(generation.check_game(row, 0, op, limits, 'frozen'), row['source_sha256'])
        for opening, options, revision in [
            (dict(op, moves=['d2d4']), limits, 'frozen'),
            (dict(op, family='other'), limits, 'frozen'),
            (op, dict(limits, max_plies=100), 'frozen'),
            (op, limits, 'foreign'),
        ]:
            with self.assertRaises(ValueError):
                generation.check_game(row, 0, opening, options, revision)

    def test_extension_is_derived_from_the_development_winner_and_actual_child(self):
        store = Evidence()
        store['development/base.json'] = encode(
            dict(
                enters_qualification=False,
                selected='full128',
                research_decision={'action': 'stronger-trajectories'},
            )
        )
        store['dataset-16384.json'] = encode(dict(id='base'))
        store['dataset-32768.json'] = encode(
            dict(id='child', first=16384, end=32768, parents=['base'])
        )
        parent = dict(
            settings=dict(dataset='base', validation_dataset='base', width=128, topology='linear'),
            run=dict(training_id='winner', checkpoint_step=44),
        )
        store['fits/full128.json'] = encode(parent)
        config, cursor = fitting.extension_fit(store, 'base')
        self.assertEqual(
            (config, cursor),
            (('full128-extension', 32768, 128, 'linear'), {'training_id': 'winner', 'step': 44}),
        )
        store['dataset-32768.json'] = encode(dict(id='base', first=0, end=16384, parents=[]))
        with self.assertRaisesRegex(ValueError, 'cumulative'):
            fitting.extension_fit(store, 'base')

    def test_retained_game_inputs_replay_against_the_frozen_opening(self):
        import mshogi_learning as native

        op = dict(id='op', family='family', moves=['e2e4'])
        limits = generation.settings(False, 131072)
        root = list(native.encode_roots([{'moves': op['moves']}])[0])
        row = dict(
            index=0,
            opening_id='op',
            settings=limits,
            seed=int(digest(encode([555, 'op']))[:16], 16),
            game=dict(moves=['e7e5'], samples=[dict(ply=0, inputs=root)]),
        )
        generation.check_game(row, 0, op, limits, 'frozen', verify_original=True)
        with self.assertRaisesRegex(ValueError, 'disagree with replay'):
            generation.check_game(
                row, 0, dict(op, moves=['d2d4']), limits, 'frozen', verify_original=True
            )

    def test_mixed_play_cannot_satisfy_stronger_trajectory_child(self):
        job = dict(operation='generate', teacher_nodes=131072, force_strong=False)
        manifest = dict(settings=dict(producer_manifests=[dict(settings=job)]))
        with self.assertRaisesRegex(ValueError, 'producer settings'):
            fitting.verify_extension_policy(manifest, 'stronger-trajectories', 131072)
        job['force_strong'] = True
        fitting.verify_extension_policy(manifest, 'stronger-trajectories', 131072)
        with self.assertRaisesRegex(ValueError, 'producer settings'):
            fitting.verify_extension_policy(manifest, 'stronger-trajectories', 32768)

    def test_equal_node_and_clocked_results_can_use_the_same_development_family(self):
        store, evidence = Evidence(), Evidence()
        store['fits/narrow.json'] = encode(dict(run=dict(model_id='model')))
        store['baseline.json'] = encode(
            dict(settings=dict(evaluator='classical', binary_sha256='frozen'))
        )
        cfg = dict(image='image', series='node', openings_sha256='catalog', slots=1)
        catalog = dict(development=[dict(id='book-0', family='family-0')])
        engines = [
            dict(model_identity='model', model_sha256='model', executable_sha256='frozen'),
            dict(model_identity='classical', executable_sha256='frozen'),
        ]
        raw = encode(
            dict(
                partition='development',
                candidate='narrow',
                openings_sha256='catalog',
                slots=1,
                image='image',
                config=dict(
                    engines=engines,
                    time_control='untimed',
                    work=dict(depth=None, nodes=50000, movetime_ms=None),
                ),
            )
        )
        evidence['matches/node/narrow/configuration.json'] = raw
        evidence['matches/node/narrow/00000/pair.json'] = encode(
            dict(pair(0, 0.5), configuration_sha256=digest(raw))
        )
        args = store, evidence, catalog, cfg, 'narrow', 0, 1, 'development'
        self.assertEqual(decision.read_pairs(*args, equal_nodes=True)[0]['pair_score'], 0.5)
        with self.assertRaisesRegex(ValueError, 'clock or work limits'):
            decision.read_pairs(*args)
