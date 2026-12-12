"""Shared campaign machinery: estimators, reservation, blocks, screen, formal stop and replay."""
import math
import random
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.experiments.core import decode, encode
from tools.learning.campaign import (clock, estimate, families, formal, jobs, matches, objects,
                                     replay, screen)
from tools.learning.tests.test_lifecycle import MemoryStore


def row(i, score, source='human', family=None):
    scores = [None, None] if score is None else [min(score * 2, 1.0), max(score * 2 - 1.0, 0.0)]
    return dict(i=i, opening=f'{source}-{i}', family=family or f'f{i}', source=source,
                scores=scores, pair_score=score)


def balanced(scores):
    """Rows alternating human and legal families."""
    return [row(i, s, ('human', 'legal')[i % 2]) for i, s in enumerate(scores)]


class EstimateTests(unittest.TestCase):
    def test_stratified_weights_each_source_equally(self):
        rows = [row(0, 1.0, 'human'), row(1, 0.5, 'human'), row(2, 0.0, 'legal'), row(3, 0.5, 'legal')]
        value = estimate.stratified(rows)
        self.assertEqual(value['score'], 0.5)
        expected = math.sqrt((0.125 / 2 + 0.125 / 2) / 4)
        self.assertAlmostEqual(value['se'], expected)
        with self.assertRaisesRegex(ValueError, 'unequal source'):
            estimate.stratified(rows[:3])
        with self.assertRaisesRegex(ValueError, 'dependent families'):
            estimate.stratified([dict(r, family='same') for r in rows])

    def test_source_comes_from_the_row_or_the_opening_id(self):
        self.assertEqual(estimate.source(dict(opening='legal-leaf-7')), 'legal')
        self.assertEqual(estimate.source(dict(opening='x-1', source='book')), 'book')

    def test_paired_difference_uses_pairs_both_scored(self):
        left = [row(0, 1.0), row(1, 0.5), row(2, None), row(3, 1.0)]
        right = [row(0, 0.5), row(1, 0.5), row(2, 1.0), row(3, 0.0)]
        value = estimate.paired(left, right)
        self.assertEqual(value['pairs'], 3)
        self.assertAlmostEqual(value['mean'], 0.5)
        with self.assertRaisesRegex(ValueError, 'different families'):
            estimate.paired(left, [dict(r, family='other') for r in right])

    def test_ordered_sprt_stops_at_the_first_boundary(self):
        rows = [row(i, 1.0) for i in range(200)]
        result = estimate.ordered_sprt(rows)
        self.assertEqual(result['decision'], 'H1')
        self.assertEqual(result['prefix'], 30)
        self.assertEqual(result['overshoot'], 170)
        losing = estimate.ordered_sprt([row(i, 0.0) for i in range(100)])
        self.assertEqual((losing['decision'], losing['prefix']), ('H0', 30))


class FamilyTests(unittest.TestCase):
    def candidate(self, i, source):
        return dict(id=f'{source}-{i}', source=source, root=f'r{source}{i}', prefix=f'p{source}{i}',
                    family=f'F{source}{i}', moves=[])

    def test_reserve_skips_exposure_and_alternates_sources(self):
        rows = [self.candidate(i, s) for s in ('human', 'legal') for i in range(6)]
        rows.append(dict(self.candidate(9, 'book')))
        exposed = {'Fhuman0', 'rlegal1', 'phuman2'}
        banks = families.reserve(rows, exposed, dict(development=2, spares=1), ('human', 'legal'),
                                 order=lambda r: r['id'])
        self.assertEqual([r['id'] for r in banks['development']],
                         ['human-1', 'legal-0', 'human-3', 'legal-2'])
        self.assertEqual([r['id'] for r in banks['spares']], ['human-4', 'legal-3'])
        self.assertTrue(all(r['role'] == 'development' for r in banks['development']))
        with self.assertRaisesRegex(ValueError, 'insufficient fresh families'):
            families.reserve(rows, exposed, dict(development=5), ('human', 'legal'), lambda r: r['id'])

    def test_one_family_is_reserved_once(self):
        rows = [dict(self.candidate(i, 'human'), family='shared') for i in range(3)]
        rows += [self.candidate(i, 'legal') for i in range(3)]
        with self.assertRaisesRegex(ValueError, 'insufficient'):
            families.reserve(rows, set(), dict(development=2), ('human', 'legal'), lambda r: r['id'])

    def test_a_family_with_any_exposed_member_is_blocked(self):
        old = [dict(root='m', prefix='n', family='x')]
        new = [dict(id='human-a', source='human', root='b', prefix='c'),
               dict(id='human-b', source='human', root='m', prefix='c'),
               dict(id='legal-c', source='legal', root='d', prefix='e')]
        families.link(old, new)
        with self.assertRaisesRegex(ValueError, 'insufficient'):
            families.reserve(new, {'m', 'n', 'x'}, dict(development=1), ('human', 'legal'),
                             lambda r: r['id'])

    def test_link_joins_transpositions_and_stored_families(self):
        old = [dict(root='a', prefix='b', family='z')]
        new = [dict(root='c', prefix='b'), dict(root='a', prefix='d'), dict(root='e', prefix='f')]
        families.link(old, new)
        self.assertEqual({r['family'] for r in old + new[:2]}, {'a'})
        self.assertEqual(new[2]['family'], 'e')

    def test_ledger_reads_key_lists_rows_banks_and_decisions(self):
        store = MemoryStore()
        refs = [objects.save(store, 'keys.json.gz', ['k1', 'k2']),
                objects.save(store, 'bank.json', [dict(id='h-1', family='f1', root='r1', prefix='p1')]),
                objects.save(store, 'catalog.json', dict(qualification=[dict(id='q', family='f2')])),
                'decision.json']
        objects.save(store, 'decision.json', dict(action='pass', rows=[dict(family='f3')]))
        self.assertEqual(families.ledger(store, refs), {'k1', 'k2', 'f1', 'r1', 'p1', 'f2', 'f3'})


class BlockTests(unittest.TestCase):
    def setUp(self):
        self.store, self.evidence = MemoryStore(), MemoryStore()
        bank = [dict(id=f"{('human', 'legal')[i % 2]}-{i}", family=f'f{i}') for i in range(8)]
        spares = [dict(id=f'legal-s{i}', family=f's{i}', source='legal') for i in range(3)]
        spares.insert(1, dict(id='human-s0', family='hs0'))
        self.cfg = dict(series='dev', bank=objects.save(self.store, 'bank.json', bank),
                        spares=objects.save(self.store, 'spares.json', spares), candidates=['c'],
                        opponent='o', first=0, end=8, stage='first')

    def test_unscored_pair_is_replaced_by_the_next_same_source_spare(self):
        rows = balanced([0.5, 1.0, 0.5, None, 0.5, 1.0, 1.0, 0.5])

        def read(store, evidence, cfg, candidate, first=None, end=None):
            if cfg['series'] == 'dev':
                return rows
            bank = objects.fetch(store, cfg['bank'])
            self.assertEqual([r['id'] for r in bank], ['legal-s0'])
            return [dict(i=0, opening='legal-s0', family='s0', scores=[1, 0], pair_score=0.5)]

        with patch.object(matches, 'read', read):
            result = clock.summarize(self.store, self.evidence, self.cfg,
                                     lambda score, se: 'pass' if score >= 0.53 else 'stop')
        stored = objects.fetch(self.store, result['result'])
        self.assertEqual(stored['rows'][3]['replaces'], 'legal-3')
        self.assertEqual(stored['rows'][3]['i'], 3)
        self.assertEqual(result['action'], 'pass')
        self.assertEqual(set(stored['sources']), {'human', 'legal'})

    def test_a_later_block_takes_spares_that_no_block_used(self):
        rows = balanced([0.5, 1.0, 0.5, None, 0.5, 1.0, 1.0, 0.5])
        objects.save(self.store, 'clocks/other-spares.json.gz', [dict(id='legal-s0', family='s0')])
        with patch.object(matches, 'read', lambda *a, **k: rows):
            series, _ = clock.replacement(self.store, self.evidence, self.cfg)
        self.assertEqual([r['id'] for r in objects.fetch(self.store, series['bank'])], ['legal-s1'])

    def test_a_continued_block_needs_an_earlier_continue(self):
        before = objects.save(self.store, 'clocks/first.json', dict(action='stop', rows=[]))
        with patch.object(matches, 'read', lambda *a, **k: balanced([0.5] * 8)):
            with self.assertRaisesRegex(ValueError, 'did not continue'):
                clock.summarize(self.store, self.evidence, dict(self.cfg, previous=before, stage='second'),
                                lambda score, se: 'pass')


class ScreenTests(unittest.TestCase):
    def test_drop_rule_compares_with_the_leader(self):
        rng = random.Random(5)
        base = [rng.choice([0.0, 0.5, 0.5, 1.0]) for _ in range(64)]
        tables = {
            'a': balanced(base),
            'b': balanced([min(1.0, s + 0.5) for s in base]),
            'c': balanced([min(1.0, s + 0.5) if i % 8 == 0 else max(0.0, s - 0.5) if i % 8 == 4 else s
                            for i, s in enumerate(base)]),
        }
        result = screen.decide(tables)
        self.assertEqual(result['leader'], 'b')
        self.assertIn('a', result['dropped'])
        self.assertNotIn('b', result['dropped'])
        close = screen.decide({'a': tables['a'], 'c': tables['c']})
        self.assertEqual((close['leader'], close['dropped']), ('a', []))

    def test_total_budget_counts_dropped_candidates_and_stops_before_a_partial_round(self):
        store, evidence = MemoryStore(), MemoryStore()
        cfg = dict(series='total', candidates=['a', 'b', 'c'], round=0, block=8,
                   maximum=32, pair_budget=41)

        def rows(store, evidence, cfg, name, first, end):
            return balanced([0.0 if name == 'c' else 0.5] * end)

        with patch.object(matches, 'read', rows):
            first = screen.summarize(store, evidence, cfg)
            self.assertEqual(first['active'], ['a', 'b'])
            self.assertFalse(first['finished'])
            last = screen.summarize(store, evidence, dict(cfg, round=1))
            self.assertTrue(last['finished'])
        self.assertEqual(objects.get(store, screen.key(cfg, 1))['allocated_pairs'], 40)
        with self.assertRaisesRegex(ValueError, 'first screen round'):
            screen.series(store, dict(cfg, pair_budget=23))

    def test_rounds_play_the_kept_candidates_until_one_is_left(self):
        store, evidence = MemoryStore(), MemoryStore()
        # c ties with the leader in round 0 and falls behind in round 1.
        rows = {'a': [0.5] * 384, 'b': [1.0] * 384, 'c': [1.0] * 64 + [1.0, 0.5] * 160}
        cfg = dict(series='s1', candidates=['a', 'b', 'c'], round=0, tasks=1)

        def read(store, evidence, cfg, name, first, end):
            self.assertEqual(first, 0)
            return balanced(rows[name][:end])

        with patch.object(matches, 'read', read):
            first = screen.summarize(store, evidence, cfg)
            self.assertEqual(first['active'], ['b', 'c'])
            self.assertEqual(screen.series(store, dict(cfg, round=1))['candidates'], ['b', 'c'])
            self.assertEqual(screen.series(store, dict(cfg, round=1))[('first')], 64)
            second = screen.summarize(store, evidence, dict(cfg, round=1))
        self.assertEqual((second['active'], second['finished']), (['b'], True))
        state = objects.get(store, screen.key(cfg, 1))
        self.assertEqual(set(state['dropped']), {'a', 'c'})
        self.assertEqual(state['candidates']['b']['sources']['human']['pairs'], 64)
        with self.assertRaisesRegex(ValueError, 'finished'):
            screen.series(store, dict(cfg, round=2))


FORMAL = dict(series='formal', candidates=['c'], opponent='o', first=0, end=40, clock='60+0.6',
              slots=2, image='img', players=dict(c=dict(model='m1'), o=dict(model='m0')))


class FormalTests(unittest.TestCase):
    def plan(self, store, **change):
        values = dict(series='formal', candidate='c', opponent='o', candidate_model='m1',
                      opponent_model='m0', bank='b' * 64, maximum=40, sprt=estimate.SPRT,
                      clock='60+0.6', slots=2, image='img')
        return objects.save(store, 'formal-plan.json', dict(values, **change))

    def test_settings_must_match_the_approved_plan(self):
        store = MemoryStore()
        cfg = dict(FORMAL, bank=dict(key='bank', sha256='b' * 64), plan=self.plan(store))
        self.assertEqual(formal.check(store, cfg)['maximum'], 40)
        with self.assertRaisesRegex(ValueError, r"\['maximum'\]"):
            formal.check(store, dict(cfg, end=12))
        with self.assertRaisesRegex(ValueError, 'candidate_model'):
            formal.check(store, dict(cfg, players=dict(c=dict(model='m9'), o=dict(model='m0'))))

    def test_observer_writes_the_stop_at_the_first_boundary(self):
        evidence = MemoryStore()
        bank = [dict(id=f'q-{i}', family=f'f{i}') for i in range(40)]
        cfg = dict(series='formal', candidates=['c'], end=40)
        for i in range(35):
            evidence[matches.pair_key('formal', 'c', i) + '/pair.json'] = encode(
                dict(row(i, 1.0), opening=f'q-{i}', configuration_sha256='id'))
        observer = formal.Observer(evidence, cfg, bank, 'id')
        self.assertTrue(observer.advance())
        stop = decode(evidence['matches/formal/stop.json'])
        self.assertEqual((stop['decision'], stop['prefix']), ('H1', 30))
        rows = [decode(evidence[matches.pair_key('formal', 'c', i) + '/pair.json']) for i in range(30)]
        self.assertEqual(formal.verify(rows, stop, 40)['decision'], 'H1')
        with self.assertRaisesRegex(ValueError, 'differs'):
            formal.verify(rows[:29] + [dict(rows[29], pair_score=0.0)], stop, 40)

    def test_a_formal_test_is_one_clocked_candidate(self):
        with self.assertRaisesRegex(ValueError, 'one clocked candidate'):
            formal.check(MemoryStore(), dict(candidates=['a'], first=0, nodes=50_000))


class JobTests(unittest.TestCase):
    def test_worker_checks_identity_and_dispatches_the_operation(self):
        evidence = MemoryStore()
        program = types.SimpleNamespace(STORE='gs://b/store', EVIDENCE='gs://b/runs', APPROVAL='approved',
                                        OPERATIONS=dict(echo=lambda s, cfg, w, i: dict(index=i)))
        cfg = dict(job='j1', tasks=2, operation='echo', store=program.STORE, evidence=program.EVIDENCE,
                   approval=program.APPROVAL)
        with patch.object(jobs, 'settings', lambda uri, sha: cfg), \
                patch.object(jobs.gcp, 'GCSStore', lambda uri: evidence), \
                patch.dict('os.environ', BATCH_TASK_INDEX='1'):
            self.assertEqual(jobs.work(program, 'gs://b/s', 'x'), dict(index=1))
            self.assertIn('jobs/j1/task-00001.json', evidence)
            program.APPROVAL = 'other'
            with self.assertRaisesRegex(ValueError, 'identity differs'):
                jobs.work(program, 'gs://b/s', 'x')


class ReplayTests(unittest.TestCase):
    def test_replay_rederives_a_stored_block_and_rejects_a_changed_action(self):
        store = MemoryStore()
        rule = lambda score, se: 'pass' if score >= 0.53 else 'stop'
        rows = balanced([1.0, 0.5, 0.5, 1.0] * 8)
        objects.save(store, 'clocks/first.json', dict(clock.decide(rows, rule), rows=rows))
        objects.save(store, 'clocks/bad.json', dict(clock.decide(rows, rule), rows=rows, action='stop'))
        campaign = types.ModuleType('tools.learning.campaigns.example')
        campaign.STORE = 'gs://b/example'
        campaign.RULES = dict(first=rule)
        campaign.DECISIONS = [dict(kind='clock', key='clocks/first.json', rule='first')]
        with patch.object(replay, 'GCSStore', lambda uri: store):
            (line,) = replay.run(campaign)
            self.assertEqual((line['campaign'], line['outcome']), ('example', 'pass'))
            campaign.DECISIONS = [dict(kind='clock', key='clocks/bad.json', rule='first')]
            with self.assertRaisesRegex(ValueError, 'stored action'):
                replay.run(campaign)

    def test_replay_rederives_a_stored_screen_round(self):
        store, evidence = MemoryStore(), MemoryStore()
        rows = {'a': [0.5] * 64, 'b': [0.5] * 64}
        cfg = dict(series='s', candidates=['b', 'a'], round=0, tasks=1)
        with patch.object(matches, 'read', lambda s, e, c, n, f, end: balanced(rows[n][:end])):
            screen.summarize(store, evidence, cfg)
        campaign = types.ModuleType('tools.learning.campaigns.example')
        campaign.STORE = 'gs://b/example'
        campaign.DECISIONS = [dict(kind='screen', key=screen.key(cfg, 0))]
        with patch.object(replay, 'GCSStore', lambda uri: store):
            (line,) = replay.run(campaign)
        self.assertEqual(line['outcome'], 'b')

    def test_finished_campaigns_name_only_known_decision_kinds(self):
        from tools.learning.campaigns import msh555, msh556, msh556_leaves
        for campaign in (msh555, msh556, msh556_leaves):
            for entry in campaign.DECISIONS:
                self.assertIn(entry['kind'], {*replay.KINDS, 'approval'})
                if entry['kind'] == 'clock':
                    self.assertIn(entry['rule'], campaign.RULES)
        self.assertEqual(msh556_leaves.APPROVED['model'], msh555.F1_MODEL)


if __name__ == '__main__':
    unittest.main()
