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
        selected, bad, _, _ = confirm.eligible_bank(original, choices, paths, roots, set(), set(), lambda r: 0)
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
