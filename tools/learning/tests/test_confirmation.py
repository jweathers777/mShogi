import unittest

from tools.learning.campaigns import msh556_confirmation as confirm


class ConfirmationBank(unittest.TestCase):
    def test_keep_innocent_slots_and_replace_from_same_source(self):
        def row(n, source):
            return dict(id=n, family=n, source=source)

        original = [row('h0', 'human'), row('l0', 'legal'), row('h1', 'human'), row('l1', 'legal')]
        choices = [row('h2', 'human'), row('l2', 'legal'), row('l3', 'legal')]
        roots = {r['family']: {r['family']} for r in original + choices}
        paths = {f: set(v) for f, v in roots.items()}
        paths['l0'].add('h0')
        paths['l2'].add('h1')
        selected, bad, _, _ = confirm.eligible_bank(
            original, choices, paths, roots, set(), set(), lambda r: 0
        )
        self.assertEqual(bad, [1])
        self.assertEqual([r['id'] for r in selected], ['h0', 'l3', 'h1', 'l1'])

    def test_no_fresh_family_fails_before_play(self):
        row = dict(id='l', family='l', source='legal')
        with self.assertRaisesRegex(ValueError, 'insufficient fresh legal'):
            confirm.eligible_bank([row], [row], {'l': {'l'}}, {'l': {'l'}}, {'l'}, set(), lambda r: 0)

    def test_registered_frozen_executable_is_used_and_checked(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from tools.experiments.core import digest
        from tools.learning.campaign import matches

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            identity = digest(b'frozen engine')
            binary = root / identity
            binary.write_bytes(b'frozen engine')
            cfg = dict(players={'old': dict(model=None, frozen_binary=identity), 'current': dict(model=None)})
            with patch.object(matches, 'ENGINE', str(root / 'current')):
                players = matches.install(None, cfg, root)
                self.assertEqual(players['old']['path'], str(binary))
                self.assertEqual(players['current']['path'], str(root / 'current'))
                binary.write_bytes(b'wrong engine')
                with self.assertRaisesRegex(ValueError, 'frozen executable'):
                    matches.install(None, cfg, root)

    def test_formal_order_and_bidirectional_reserve_intersections(self):
        from tools.learning.campaigns import msh556_formal_bank as bank

        pattern = ['book', 'legal', 'human', 'legal']
        rows = [dict(id=str(i), family=str(i), source=pattern[i % 4]) for i in range(16)]
        roots = {r['family']: {r['family']} for r in rows}
        paths = {f: set(v) for f, v in roots.items()}
        paths['1'].add('4')
        order, eligible, crossing = bank.choose(rows, list(range(16)), paths, roots, {'2'}, maximum=8)
        self.assertEqual(order, [0, 3, 6, 5, 8, 7, 10, 9])
        self.assertEqual(crossing, {'1', '4'})
        self.assertNotIn(2, eligible)
        self.assertFalse(bank.choose(rows, list(range(8)), paths, roots, {'2'}, maximum=8)[0])

    def test_proposed_plan_cannot_start_formal_play(self):
        from tools.learning.campaigns import msh556_formal_bank as bank

        with self.assertRaisesRegex(ValueError, 'separate owner-approved plan'):
            bank.check_approved(None, {'plan': {'key': 'formal/proposed-64m-plan.json'}}, None)

    def test_self_reservation_includes_the_linked_sibling_terminal(self):
        from tools.learning.campaigns import msh556_formal_bank as bank

        stored = [dict(id='retained', family='a', moves=['e2e4'])]
        candidates = [
            dict(id='retained', root='y', prefix='a', moves=['e2e4']),
            dict(id='alternate', root='z', prefix='a', moves=['e2e4', 'e7e5']),
            dict(id='independent', root='w', prefix='b', moves=['d2d4']),
        ]
        self.assertEqual(bank.structural_aliases([], candidates, stored, stored), {'a', 'y', 'z'})

    def test_approval_copy_must_bind_the_published_proposal(self):
        from tools.learning.campaigns import msh556_formal_bank as bank
        from tools.learning.tests.test_lifecycle import MemoryStore

        store = MemoryStore()
        store[bank.PROPOSED_PLAN] = b'proposed'
        with self.assertRaisesRegex(ValueError, 'published proposal digest'):
            bank.check_approved(store, {'plan': {'key': bank.APPROVED_PLAN, 'sha256': '0' * 64}}, None)

    def test_used_formal_boards_start_at_the_registered_opening(self):
        from tools.learning.campaigns import msh556_formal_bank as bank

        game = dict(initial_fen='initial', moves=['e2e4', 'e7e5', 'g1f3', 'b8c6'])
        opening = dict(moves=['e2e4', 'e7e5'])
        self.assertEqual(bank.played_trajectory(game, opening), ({'fen': 'initial'}, game['moves'], [2, 3, 4]))
        self.assertEqual(bank.played_trajectory(game, {'moves': []})[2], [0, 1, 2, 3, 4])
        with self.assertRaisesRegex(ValueError, 'registered opening'):
            bank.played_trajectory(game, {'moves': ['d2d4']})
