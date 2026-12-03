import unittest

from tools.experiments.core import decode, encode
from tools.learning.bootstrap import audit, decision, formal, generation, matches
from tools.learning.tests.test_training import MemoryStore


class Evidence(MemoryStore):
    def exists(self, key):
        return key in self


def pair(i, score):
    halves = {0: [0, 0], 0.25: [0, 0.5], 0.5: [0, 1], 0.75: [0.5, 1], 1: [1, 1], None: [None, 1]}
    return dict(
        i=i, opening=f'book-{i}', family=f'family-{i}', scores=halves[score], pair_score=score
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
        observer = formal.Observer(store, 'series', 'name', openings, 40)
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
