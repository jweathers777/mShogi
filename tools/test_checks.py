"""Check policy and real Git/index behavior; never build or test product code."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import checks
from ci_checks import affected, plan, tooling_affected

SOURCE = Path(__file__).resolve().parents[1]


class SelectionTests(unittest.TestCase):
    def test_docs_and_backlog_do_not_select_product_suites(self):
        paths = ['AGENTS.md', 'docs/development.md', 'backlog/tasks/msh-274.md',
                 'crates/mshogi-core/README.md', 'desktop/README.md']
        self.assertEqual(checks.integration_suites(paths), [])

    def test_rust_consumers_frontend_host_and_tooling(self):
        self.assertEqual(checks.integration_suites(['crates/mshogi-search/src/lib.rs']),
                         ['rust-format', 'rust-lint', 'rust-test', 'chess-deep-perft'])
        self.assertIn('frontend', checks.integration_suites(['crates/mshogi-core/src/lib.rs']))
        self.assertEqual(checks.integration_suites(['desktop/src/App.tsx']), ['frontend'])
        self.assertEqual(checks.integration_suites(['desktop/src-tauri/src/main.rs']), ['frontend', 'host'])
        self.assertEqual(checks.integration_suites(['tools/checks.py']), ['tooling'])
        self.assertEqual(affected(['tools/ci_checks.py']), (False, False))
        self.assertTrue(tooling_affected(['.githooks/pre-commit']))

    def test_wire_sources_generator_and_output_select_the_frontend_gate(self):
        for path in ('crates/mshogi-core/src/game.rs', 'crates/mshogi-engine/src/adapter.rs',
                     'crates/mshogi-desktop-session/src/shared.rs', 'desktop/src/wire.generated.ts',
                     'desktop/scripts/wire-types/src/schema.rs', 'desktop/scripts/wire-types/Cargo.lock'):
            with self.subTest(path=path):
                self.assertIn('frontend', checks.integration_suites([path]))
                self.assertTrue(plan('rust', 'push', {}, [path])['frontend'])
        self.assertEqual(checks.integration_suites(['desktop/src/wire.generated.ts']), ['frontend'])

    def test_position_changes_run_both_sides_locally_and_in_routine_ci(self):
        for game in ('chess', 'shogi', 'xiangqi', 'tori', 'chu', 'tenjiku'):
            native = f'crates/mshogi-core/src/{game}/legal.rs'
            search = ('crates/mshogi-search/src/chess_bitboard/mod.rs' if game == 'chess'
                      else f'crates/mshogi-search/src/{game}/position.rs')
            for path in (native, search):
                with self.subTest(path=path):
                    suites = checks.integration_suites([path])
                    self.assertIn('rust-test', suites)
                    self.assertNotIn('rules-perft', suites)
                    self.assertNotIn('search-smoke', suites)
                    self.assertEqual('chess-deep-perft' in suites, game == 'chess')
                    for event in ('push', 'pull_request'):
                        ci = plan('rust', event, {}, [path])
                        self.assertTrue(ci['search'] and ci['rules_perft'])
                        self.assertEqual(ci['chess_deep_perft'], game == 'chess')

    def test_position_fixtures_select_both_sides_without_a_workspace_run(self):
        for path in ('tests/fixtures/chess/divide.json', 'tests/fixtures/shogi/board-rules.json',
                     'tests/fixtures/xiangqi/board.json', 'docs/m4/tori/fixtures.json',
                     'docs/m4/chu/fixtures.json', 'docs/m4/tenjiku/fixtures.json'):
            with self.subTest(path=path):
                suites = checks.integration_suites([path])
                self.assertIn('search-smoke', suites)
                self.assertIn('rules-perft', suites)
                self.assertNotIn('rust-test', suites)
                ci = plan('rust', 'push', {}, [path])
                self.assertTrue(ci['search'] and ci['rules_perft'])
                self.assertFalse(ci['rust'] or ci['frontend'])

    def test_shared_traversal_unknown_base_and_documentation(self):
        for paths in (None, ['crates/mshogi-core/src/perft.rs'], ['Cargo.lock']):
            ci = plan('rust', 'push', {}, paths)
            self.assertTrue(ci['search'] and ci['rules_perft'] and ci['chess_deep_perft'])
            if paths:
                self.assertIn('chess-deep-perft', checks.integration_suites(paths))
        ci = plan('rust', 'push', {}, ['docs/m4/tenjiku/fixtures.md'])
        self.assertFalse(ci['search'] or ci['rules_perft'] or ci['chess_deep_perft'])

    @unittest.skipUnless(shutil.which('npm'), 'npm is not installed')
    def test_command_runner_launches_npm_on_this_platform(self):
        # Verify .cmd resolution on Windows; this neither builds nor tests a product.
        with contextlib.redirect_stdout(io.StringIO()):
            checks.execute(SOURCE, [(['npm', '--version'], '.')])

    def test_reference_tool_changes_select_only_tests_without_an_oracle(self):
        command = ([checks.sys.executable, '-B', 'tools/xiangqi/test_reference.py',
                    'LocalSentinels'], '.')
        for path in ('tools/xiangqi/compare.py', 'tools/xiangqi/test_reference.py',
                     'tools/rules_check_helpers.py'):
            self.assertEqual(checks.python_tests(SOURCE, [path]), [command])
        self.assertEqual(checks.python_tests(SOURCE, ['tools/differential_chess.py']), [])

    def test_product_commands_fail_without_continuing(self):
        with patch('checks.subprocess.run', side_effect=subprocess.CalledProcessError(4, 'cargo')) as run:
            with self.assertRaises(subprocess.CalledProcessError), contextlib.redirect_stdout(io.StringIO()):
                checks.execute(SOURCE, checks.SUITES['rust-lint'] + checks.SUITES['rust-test'])
            self.assertEqual(run.call_count, 1)


class GitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='mshogi-check-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'repo with spaces'
        self.root.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Checks test')
        self.git('config', 'user.email', 'checks@example.invalid')
        self.git('config', 'core.autocrlf', 'false')
        for path in ['tools/checks.py', 'tools/ci_checks.py', '.githooks/pre-commit', 'rust-toolchain.toml']:
            self.write(path, (SOURCE / path).read_text())
        self.write('Cargo.toml', '[workspace]\nmembers = ["crates/one", "crates/two"]\nexclude = ["desktop/src-tauri"]\nresolver = "3"\n')
        for folder, name in [('crates/one', 'one'), ('crates/two', 'two'), ('desktop/src-tauri', 'host')]:
            self.write(folder + '/Cargo.toml', f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2024"\n' + ('[workspace]\n' if name == 'host' else ''))
            self.write(folder + '/src/lib.rs', 'pub fn value() -> u8 {\n    1\n}\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.base = self.git('rev-parse', 'HEAD').decode().strip()

    def git(self, *args):
        try:
            return checks.git(self.root, *args)
        except subprocess.CalledProcessError as error:
            self.fail(error.stderr.decode(errors='replace'))

    def write(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, newline="\n")

    def test_package_selection_and_global_configuration(self):
        cmds = checks.format_commands(self.root, ['crates/one/src/lib.rs'])
        self.assertEqual(len(cmds), 1)
        self.assertIn('one', cmds[0][0])
        self.assertEqual(len(checks.format_commands(self.root, ['rust-toolchain.toml'])), 3)
        host = checks.format_commands(self.root, ['desktop/src-tauri/src/lib.rs'])
        self.assertIn('host', host[0][0])
        self.assertEqual(checks.format_commands(self.root, ['docs/note.md']), [])

    def test_changed_paths_include_deletion_rename_untracked_and_local_edits(self):
        self.git('mv', 'crates/one/src/lib.rs', 'crates/one/src/moved.rs')
        self.write('docs/new note.md', 'new\n')
        self.write('crates/two/src/lib.rs', 'pub fn other() {}\n')
        paths = checks.changed(self.root, base=self.base)
        self.assertIn('crates/one/src/lib.rs', paths)
        self.assertIn('crates/one/src/moved.rs', paths)
        self.assertIn('crates/two/src/lib.rs', paths)
        self.assertIn('docs/new note.md', paths)
        with self.assertRaises(subprocess.CalledProcessError):
            checks.changed(self.root, base='missing-ref')

    def test_python_partial_staging_uses_index_and_preserves_both_versions(self):
        self.write('example.py', 'def broken(:\n')
        self.git('add', 'example.py')
        self.write('example.py', 'answer = 42\n')
        with self.assertRaises(SyntaxError):
            checks.hook(self.root)
        self.git('add', 'example.py')
        self.write('example.py', 'def broken(:\n')
        before = self.git('write-tree')
        checks.hook(self.root)
        self.assertEqual(before, self.git('write-tree'))
        self.assertEqual((self.root / 'example.py').read_text(), 'def broken(:\n')
        self.assertFalse((self.root / '__pycache__').exists())

    def test_real_rustfmt_checks_staged_package_not_working_tree(self):
        path = 'crates/one/src/lib.rs'
        good = (self.root / path).read_text()
        self.write(path, 'pub fn value()->u8{2}\n')
        self.git('add', path)
        self.write(path, good)
        before = self.git('write-tree')
        with self.assertRaises(subprocess.CalledProcessError), contextlib.redirect_stdout(io.StringIO()):
            checks.hook(self.root)
        self.assertEqual(before, self.git('write-tree'))
        self.assertEqual((self.root / path).read_text(), good)
        self.write(path, good.replace('1', '2'))
        self.git('add', path)
        self.write(path, 'pub fn broken(\n')
        # An unrelated malformed package must not be formatted.
        self.write('crates/two/src/lib.rs', 'pub fn also_broken(\n')
        with contextlib.redirect_stdout(io.StringIO()):
            checks.hook(self.root)
        self.assertFalse((self.root / 'target').exists())

    def test_hook_formatting_cannot_download_dependencies_or_toolchains(self):
        self.write('crates/one/src/lib.rs', 'pub fn value() -> u8 {\n    2\n}\n')
        self.git('add', 'crates/one/src/lib.rs')
        with patch('checks.execute') as execute:
            checks.hook(self.root)
        commands = execute.call_args.args[1]
        self.assertTrue(commands)
        self.assertTrue(all(command[:2] == ['cargo', 'fmt'] for command, _ in commands))
        self.assertEqual(execute.call_args.kwargs['env']['CARGO_NET_OFFLINE'], 'true')
        self.assertEqual(execute.call_args.kwargs['env']['RUSTUP_AUTO_INSTALL'], '0')

    def test_initial_commit_and_deleted_python(self):
        self.write('example.py', 'answer = 42\n')
        self.git('add', 'example.py')
        self.git('commit', '-qm', 'python')
        self.git('rm', 'example.py')
        checks.hook(self.root)
        initial = self.root / 'initial'
        initial.mkdir()
        checks.git(initial, 'init', '-q')
        (initial / 'notes.md').write_text('first commit\n', newline='\n')
        checks.git(initial, 'add', 'notes.md')
        checks.hook(initial)

    def test_installed_hook_blocks_bad_commit_and_keeps_checkpoint_push_free(self):
        with contextlib.redirect_stdout(io.StringIO()):
            checks.install(self.root)
            checks.install(self.root)
        self.write('notes.md', 'bad trailing space \n')
        self.git('add', 'notes.md')
        result = subprocess.run(['git', 'commit', '-qm', 'bad'], cwd=self.root, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.write('notes.md', 'good\n')
        self.git('add', 'notes.md')
        self.git('commit', '-qm', 'good')
        self.assertFalse((self.root / '.githooks/pre-push').exists())
        self.assertFalse((self.root / 'target').exists())
        self.assertFalse((self.root / 'desktop/node_modules').exists())

    def test_cli_ci_script_selection_uses_event_and_no_product_commands(self):
        self.write('example.py', 'answer = 42\n')
        self.git('add', 'example.py')
        self.git('commit', '-qm', 'script change')
        event = Path(self.temp.name) / 'event.json'
        event.write_text(json.dumps({'before': self.base}))
        env = dict(os.environ, GITHUB_EVENT_PATH=str(event), GITHUB_EVENT_NAME='push')
        command = [checks.sys.executable, 'tools/checks.py', 'run', '--ci', '--scripts-only']
        result = subprocess.run(command, cwd=self.root, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('no product suites', result.stdout)
        self.assertNotIn('cargo', result.stdout)
        self.write('example.py', 'def broken(:\n')
        result = subprocess.run(command, cwd=self.root, env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('example.py', result.stderr)

    def test_dry_run_does_not_execute_checks(self):
        self.write('crates/one/src/lib.rs', 'pub fn broken(\n')
        command = [checks.sys.executable, 'tools/checks.py', 'run', '--base', self.base, '--dry-run']
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('cargo test', result.stdout)
        self.assertFalse((self.root / 'target').exists())

    def test_hook_checkout_keeps_lf_with_autocrlf_enabled(self):
        self.write('.gitattributes', '/.githooks/* text eol=lf\n')
        self.git('add', '.gitattributes')
        self.git('commit', '-qm', 'hook attributes')
        self.git('config', 'core.autocrlf', 'true')
        (self.root / '.githooks/pre-commit').unlink()
        self.git('checkout', '--', '.githooks/pre-commit')
        self.assertNotIn(b'\r', (self.root / '.githooks/pre-commit').read_bytes())
        with contextlib.redirect_stdout(io.StringIO()):
            checks.install(self.root)
        self.write('notes.md', 'windows checkout\n')
        self.git('add', 'notes.md')
        self.git('commit', '-qm', 'commit with autocrlf')

    def test_installer_preserves_existing_hook_configuration(self):
        self.git('config', 'core.hooksPath', '/custom/hooks')
        with self.assertRaises(RuntimeError):
            checks.install(self.root)
        self.assertEqual(self.git('config', '--get', 'core.hooksPath').strip(), b'/custom/hooks')
        self.git('config', '--unset', 'core.hooksPath')
        (self.root / '.git/hooks/pre-commit').write_text('#!/bin/sh\nexit 0\n')
        with self.assertRaises(RuntimeError):
            checks.install(self.root)

    def test_hook_in_linked_worktree(self):
        with contextlib.redirect_stdout(io.StringIO()):
            checks.install(self.root)
        other = Path(self.temp.name) / 'linked worktree'
        self.git('worktree', 'add', '-qb', 'linked', str(other))
        (other / '.githooks/pre-commit').chmod(0o755)
        (other / 'notes.md').write_text('linked worktree\n', newline='\n')
        checks.git(other, 'add', 'notes.md')
        checks.git(other, 'commit', '-qm', 'linked commit')
        self.assertEqual(checks.git(other, 'config', '--get', 'core.hooksPath').strip(), b'.githooks')


if __name__ == '__main__':
    unittest.main()
