import collections
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, generate

FIXTURE = Path(__file__).resolve().parents[1] / 'fixture'
START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'


class MemoryStore(dict):
    def get(self, name):
        return self[name]

    def put(self, name, data):
        if name in self:
            return False
        self[name] = data
        return True


class DatasetTests(unittest.TestCase):
    def test_partitions_and_conflicting_teacher_observations(self):
        self.assertEqual([generate.partition(s) for s in ('italian', 'dutch-defense', 'london')],
                         ['train', 'validation', 'test'])
        # Same actual model inputs, even if the labels, game or root rights differ.
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table candidates(seq integer primary key, identity blob, part text, row blob)')
        for key, part, cp in [(1,'train',1), (2,'train',2), (1,'test',3), (2,'train',4), (3,'validation',5)]:
            db.execute('insert into candidates(identity,part,row) values (?,?,?)',
                       (key, part, encode({'cp': cp})))
        with tempfile.TemporaryDirectory() as temp:
            writers = {p: assets.Shards(Path(temp), p) for p in assets.PARTS}
            counts = collections.Counter()
            generate.split_samples(db, writers, counts)
            self.assertEqual(dict(counts), dict(cross_split=2, within_split=1, train=1, validation=1))
            self.assertEqual(decode(writers['train'].raw.getvalue()), {'cp':2})

    def test_shard_round_trip_corruption_and_create_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            staging = root/'stage'
            staging.mkdir()
            writers = {kind: assets.Shards(staging, kind, target=20) for kind in assets.KINDS}
            for n in range(5):
                writers['train'].add({'n':n})
            manifest = dict(schema=assets.SCHEMA, parents=[], shards={k:w.flush() for k,w in writers.items()})
            dataset_id = assets.install(staging, root, manifest)
            store = MemoryStore()
            assets.publish(root, dataset_id, store)
            assets.publish(root, dataset_id, store)
            self.assertEqual(next(reversed(store)), dataset_id+'/manifest.json')
            assets.fetch(root/'copy', dataset_id, store)
            dataset = assets.Dataset(root/'copy', dataset_id)
            self.assertEqual(list(dataset.rows('train')), [{'n':n} for n in range(5)])
            shard = manifest['shards']['train'][0]['name']
            store[f'{dataset_id}/{shard}'] = b'wrong'
            with self.assertRaisesRegex(ValueError, 'conflicting immutable'):
                assets.publish(root, dataset_id, store)
            with self.assertRaisesRegex(ValueError, 'checksum'):
                assets.fetch(root/'damaged', dataset_id, store)
            self.assertFalse((root/'damaged'/dataset_id/'manifest.json').exists())
            with self.assertRaisesRegex(ValueError, 'checksum'):
                assets.checked_manifest(b'{}', dataset_id)

    def test_classical_teacher_uses_its_own_search_after_product_promotion(self):
        import mshogi_learning as native
        model = '0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49'
        data = (Path(__file__).resolve().parents[3] / 'desktop/src-tauri/models' / (model + '.nnue')).read_bytes()
        roots = [({}, 1, 4000)]
        classical, = native.judge_classical_roots(roots)
        qualified, = native.judge_roots(roots, data, model)
        self.assertEqual((classical['score'], qualified['score']), (52, 35))
        settings = dict(play_nodes=4000, play_depth=1, teacher_nodes=8000, teacher_depth=1,
                        table_mb=1, max_plies=1)
        game, = native.generate_games([{}], [1], settings)
        self.assertEqual(game['moves'], [classical['action']])
        self.assertNotEqual(game['moves'], [qualified['action']])

    def test_native_rules_scores_and_complete_iteration(self):
        import mshogi_learning as native
        inputs = native.encode_roots([{'fen':'7k/8/2n5/8/8/8/1P6/K7 b - - 0 1'}])
        self.assertEqual(list(inputs[0]), [[82,327,433,760], [9,320,490,767]])
        # Castling rights and move counters affect the rules, but are absent from this encoding.
        self.assertEqual(native.encode_roots([{'fen':START}]), native.encode_roots([{'fen':START.replace('KQkq - 0 1','- - 7 9')}]))
        with self.assertRaises(ValueError):
            native.encode_roots([{'moves':['e2e5']}])
        settings = dict(play_nodes=1024,play_depth=2,teacher_nodes=4096,teacher_depth=3,table_mb=1,max_plies=1)
        # One quiet move gives Fool's Mate. Its score is in the mate band.
        game, = native.generate_games([{'moves':['f2f3','e7e5','g2g4']}], [1], settings)
        self.assertEqual((game['moves'],game['first_score_twice'],game['outcome']), (['d8h4'],0,{'checkmate':{'winner':'black'}}))
        self.assertEqual((game['skips'],game['samples']), ({'mate_score':1}, []))
        # One full knight cycle repeated twice permits a current threefold claim.
        record = dict(envelope_version=2,game_kind='chess',payload=dict(schema_version=1,
            rules_profile=native.PROFILE,initial_fen=START,history_origin='standard_start',claim_policy='auto_claim',events=[]))
        game, = native.generate_games([{'record':record,'moves':['g1f3','g8f6','f3g1','f6g8']*2}], [1], settings)
        self.assertEqual((game['moves'], game['first_score_twice'], game['claim']['reason']), ([],1,'threefold'))
        unfinished, = native.generate_games([{}], [1], settings)
        self.assertIsNone(unfinished['outcome'])
        self.assertEqual(unfinished['samples'], [])
        self.assertEqual(unfinished['skips']['unfinished_game_samples'], 1)

    def test_retained_labels_and_partial_iteration(self):
        import mshogi_learning as native
        # Both sides have only knights and kings, with no possible capture now.
        # After the forced reversible ply Black claims the fifty-move draw.
        settings = dict(play_nodes=16, teacher_nodes=32, play_depth=4, teacher_depth=8, table_mb=1, max_plies=4)
        game, = native.generate_games([{'fen':'1n2k1n1/8/8/8/8/8/8/1N2K1N1 w - - 98 1'}], [1], settings)
        row, = game['samples']
        self.assertEqual((row['teacher_cp'], row['side'], row['result_to_move']), (0, 'white', .5))
        self.assertEqual(row['teacher_nodes'], 32)
        self.assertTrue(0 < row['teacher_depth'] < 8)
        # White's two extra rooks dominate Black's lone pawn. Check the signs
        # from each mover's perspective and both outcomes of the concluded win.
        settings.update(play_nodes=4096, teacher_nodes=8192, play_depth=2, teacher_depth=2, max_plies=100)
        game, = native.generate_games([{'fen':'7k/p7/2K5/8/8/8/6PP/RR6 b - - 0 1'}], [1], settings)
        self.assertEqual(game['outcome'], {'checkmate':{'winner':'white'}})
        self.assertEqual({s['side'] for s in game['samples']}, {'white','black'})
        for row in game['samples']:
            white = row['side'] == 'white'
            self.assertEqual(row['result_to_move'], float(white))
            self.assertGreater(row['teacher_cp'] * (1 if white else -1), 0)

    def test_no_iteration_fallback_and_foreign_roots(self):
        import mshogi_learning as native
        settings = dict(play_depth=2, teacher_depth=3, play_nodes=1, teacher_nodes=2, table_mb=1, max_plies=1)
        game, = native.generate_games([{}], [1], settings)
        self.assertEqual((game['moves'],game['fallback_plies'],game['play_work']), (['a2a3'],[0],[[0,1]]))
        self.assertEqual(game['skips']['missing_score'], 1)
        for opening in [{'root':{'record':{}}}, {'sfen':'position'}, {'diagram':{}}]:
            with self.assertRaises(ValueError):
                generate.position(opening)
            with self.assertRaises(ValueError):
                native.encode_roots([opening])
        with self.assertRaisesRegex(ValueError, 'root_fen differs'):
            native.encode_roots([{'root_fen':START.replace('KQkq', '-')}])

    def test_generation_provenance_reserved_roots_and_ancestry(self):
        import mshogi_learning as native
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            op = root/'openings.json'
            res = root/'reserved.json'
            op.write_bytes(encode({'openings':[{'id':'g','family':'italian','moves':['e2e4']},
                {'id':'sibling','family':'french','moves':['d2d4']},
                {'id':'alias','family':'other','fen':START.replace('KQkq', '-')}]}))
            res.write_bytes(encode({'openings':[{'id':'q','family':'french','fen':START}]}))
            settings = dict(play_nodes=1024,play_depth=2,teacher_nodes=4096,teacher_depth=3,table_mb=1,max_plies=2)
            # Developer builds can exercise the logic without publishing a teacher revision.
            with patch.object(native, 'REVISION', 'a'*40):
                first = generate.generate(root, op, res, settings, 17)
                self.assertEqual(first, generate.generate(root, op, res, settings, 17, batch_size=1))
                dataset = assets.Dataset(root, first)
                provenance = dataset.manifest
                self.assertEqual(provenance['openings']['sha256'], digest(op.read_bytes()))
                self.assertEqual(provenance['qualification']['sha256'], digest(res.read_bytes()))
                self.assertEqual((provenance['engine_revision'], provenance['seed'], provenance['settings']),
                                 ('a'*40, 17, settings))
                self.assertEqual(provenance['counts']['reserved_openings'], 2)
                game, = dataset.rows('games')
                self.assertEqual((game['opening_id'],game['family']), ('g','italian'))
                op.write_bytes(encode({'openings':[{'id':'new-id','family':'london','moves':['e2e4']}]}))
                with self.assertRaisesRegex(ValueError, 'different splits'):
                    generate.generate(root, op, res, settings, 18, [first])
                res.write_bytes(encode({'openings':[{'id':'x','family':'italian','moves':['g2g3']}]}))
                with self.assertRaisesRegex(ValueError, 'parent game'):
                    generate.generate(root, op, res, settings, 18, [first])


if __name__ == '__main__':
    unittest.main()
