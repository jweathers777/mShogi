"""Preserve original Chess samples, split roles and scale-probe arithmetic."""
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from tools.learning import chess_template as ct, fit, shards, template
from tools.learning.campaigns import msh556_stage3 as scale, msh556_stages as stages

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'tools/learning/fixture'


class StageTests(unittest.TestCase):
    def test_both_perspectives_round_trip_and_alias_in_mover_coordinates(self):
        for fen in ct.FIXTURE_FENS:
            cases = []
            for side, turn in enumerate(('white', 'black')):
                relative, _ = ct.encode_fen(fen, ct.PIECE_SQUARE, 1)
                row = dict(inputs=relative, side=turn, result_to_move=0.5,
                           teacher_cp=-321, ply=23)
                data = stages.pack_classical(row, 25, 82)
                board = np.frombuffer(data, shards.CHESS)
                actual, _ = shards.chess_inputs(board, ct.PIECE_SQUARE, 1)
                self.assertEqual([[x for x in sorted(half) if x != 768] for half in actual[0]],
                                 relative)
                self.assertEqual(tuple(board[name][0] for name in
                                       ('side', 'result', 'score', 'ply', 'line', 'game')),
                                 (side, 1, -321, 23, 25, 82))
                cases.append(shards.keys(board)[0])
            self.assertEqual(*cases)
            row['inputs'] = [relative[0], []]
            with self.assertRaisesRegex(ValueError, 'opponent'):
                stages.pack_classical(row, 25, 82)

    def test_scale_probes_track_reference_scores_and_keep_the_transformer(self):
        vectors = json.loads((FIXTURE / 'f1-vectors.json').read_text())
        f1 = (ROOT / 'desktop/src-tauri/models' / (vectors['model_sha256'] + '.nnue')).read_bytes()
        cases = [(*inputs, bucket) for inputs, bucket in
                 (ct.encode_fen(r['fen'], ct.PIECE_SQUARE, 1) for r in vectors['positions'])]
        self.assertEqual(stages.scaled(f1, 100), f1)
        for percent in (85, 115):
            scaled = stages.scaled(f1, percent)
            for name in ('rows', 'bias'):
                np.testing.assert_array_equal(template.decode(f1)[3][name],
                                              template.decode(scaled)[3][name])
            scores = template.integer_scores(scaled, cases)
            for score, pos in zip(scores, vectors['positions'], strict=True):
                self.assertLessEqual(abs(score - pos['score_cp'] * percent / 100), 1.0)

    def test_validation_can_hold_whole_opening_lines_across_repeated_games(self):
        _, records = shards.read(FIXTURE / 'selfplay.shard')
        repeated = records.copy()
        repeated['game'] += 1000
        train, valid, _ = fit.split(np.concatenate((records, repeated)), 4, 'line')
        self.assertFalse(set(train['line']).intersection(valid['line']))

    def test_matched_compute_counts_unlabelled_games_and_stops_at_a_game_boundary(self):
        header = dict(games=[7, 11], counts=dict(nodes=90, searches=9),
                      game_work=[[10, 1], [20, 2], [40, 4], [20, 2]])
        rows = np.zeros(5, shards.CHESS)
        rows['game'] = [7, 9, 9, 9, 10]
        # Game 8 has no retained label but used two searches.
        self.assertEqual(stages.prefix_work(header, rows, 'nodes', 69), (1, 30, 3, 9, True))
        self.assertEqual(stages.prefix_work(header, rows, 'nodes', 70), (4, 70, 7, 10, True))
        # A partial position prefix still pays for the final game's result.
        self.assertEqual(stages.prefix_work(header, rows, 'positions', 2), (2, 70, 7, 10, True))
        self.assertEqual(stages.prefix_work(header, rows, 'nodes', 100), (5, 90, 9, 11, False))

    def test_historical_root_at_an_intermediate_ply_blocks_a_family(self):
        from tools.learning.campaign import families
        moves = 'e2e4 e7e5 f1c4 b8c6 d1h5 g8f6'.split()
        short = next(families.identities([dict(moves=moves[:3])]))
        end = next(families.identities([dict(moves=moves)]))
        rows = [dict(id='seen', family='a', moves=moves),
                dict(id='distinct', family='b', moves='d2d4 d7d5'.split())]
        blocked, formal = stages.path_conflicts(rows, {short, end}, {end})
        self.assertEqual(blocked, {'a': dict(ply=3, key=short, id='seen')})
        self.assertEqual(formal, {'a'})

    def test_reuse_keeps_both_colors_only_on_identical_opening_rows(self):
        from unittest.mock import patch
        from tools.experiments.core import decode, encode
        from tools.learning.campaign import matches, objects
        from tools.learning.tests.test_lifecycle import MemoryStore
        bank, evidence = MemoryStore(), MemoryStore()
        a, b = [dict(id=i, family=i, moves=[i]) for i in ('a', 'b')]
        before = objects.save(bank, 'old-bank', [a, b])
        after = objects.save(bank, 'new-bank', [a, dict(b, moves=['changed'])])
        decision = objects.save(bank, 'decision', dict(settings=dict(series='old', bank=before)))
        for swap in range(2):
            key = matches.pair_key('old', 'historical', 0) + f'/{swap}/result.json'
            evidence[key] = encode(dict(opening='a', family='a', swapped=bool(swap),
                                        issues=[], flag_review=False, score=swap))
        cfg = dict(tasks=1, result_key='reuse', reuse=[dict(decision=decision, candidate='historical',
                                                            series='new', bank=after)])
        with patch.object(stages, 'GCSStore', return_value=evidence), patch.object(
                matches, 'read', return_value=[dict(scores=[0, 1]), dict(scores=[1, 0])]):
            result = objects.fetch(bank, stages.reuse_pairs(bank, cfg, None, 0))['new']
        self.assertEqual((result['accepted'], result['replaced']), (1, [1]))
        for swap in range(2):
            key = matches.pair_key('new', 'historical', 0) + f'/{swap}/result.json'
            self.assertEqual(decode(evidence[key])['score'], swap)
        self.assertFalse(evidence.list(matches.pair_key('new', 'historical', 1)))

    def test_exact_position_boundary_excludes_trailing_unlabelled_games(self):
        header = dict(games=[2, 4], counts=dict(nodes=90, searches=9),
                      game_work=[[40, 4], [50, 5]])
        rows = np.zeros(2, shards.CHESS)
        rows['game'] = [2, 2]
        self.assertEqual(stages.prefix_work(header, rows, 'positions', 2), (2, 40, 4, 3, True))
        self.assertEqual(stages.prefix_work(header, rows, 'positions', 3), (2, 90, 9, 4, False))
        self.assertEqual(stages.prefix_work(header, rows, 'nodes', 90), (2, 90, 9, 4, True))

    def test_historical_match_uses_the_archived_sparse_input_identity(self):
        from tools.learning import generate
        rows, keys = [], []
        for fen in ct.FIXTURE_FENS:
            inputs, _ = ct.encode_fen(fen, ct.PIECE_SQUARE, 1)
            for turn in ('white', 'black'):
                row = dict(inputs=inputs, side=turn, result_to_move=0.5, teacher_cp=0, ply=0)
                rows.append(stages.pack_classical(row, 0, 0))
                keys.append(generate.input_key(inputs))
        seen = set(keys[::4])
        records = np.frombuffer(b''.join(rows), shards.CHESS)
        self.assertEqual(stages.historical_matches(records, seen).tolist(), [k in seen for k in keys])

    def test_gate_compares_new_candidates_and_uses_only_common_families(self):
        def rows(value, count):
            return [dict(family=str(i), source=('human', 'legal')[i % 2], pair_score=value)
                    for i in range(count)]

        first = dict(tables={'carry': rows(.5, 64), 'middle': rows(.75, 64), 'deep': rows(.25, 64)})
        final = dict(tables={'carry': rows(.5, 128), 'middle': rows(.75, 128)},
                     settings=dict(candidates=['carry', 'middle', 'deep']), finished=True,
                     common_scores=dict(carry=.5, middle=.75), leader='middle')
        outcome = stages.gate_evidence([first, final], 'carry', {'budget': ['middle', 'deep']})
        self.assertTrue(outcome['above_f1_by_two_se'])
        self.assertTrue(outcome['gain_above_one_se'])
        self.assertEqual(outcome['gain_against_carry']['pairs'], 128)
        self.assertEqual(outcome['contrasts']['budget']['pairs'], 64)

        final.update(tables={'carry': rows(.75, 128), 'middle': rows(.5, 128)},
                     common_scores=dict(carry=.75, middle=.5), leader='carry')
        outcome = stages.gate_evidence([final], 'carry', {})
        self.assertEqual(outcome['best_stage2'], 'middle')
        self.assertFalse(outcome['meets_stage3_condition'])

    def test_scale_gate_uses_common_pairs_and_equal_source_weights(self):
        def row(i, value):
            return dict(i=i, opening=str(i), family=str(i), source=('human', 'legal')[i % 2],
                        pair_score=value, scores=[0.5, 0.5] if value == 0.5 else [value, value])
        a = [row(i, .5) for i in range(6)]
        b = [row(i, 1 if i % 2 == 0 else .5) for i in range(6)]
        b[-1]['pair_score'] = None
        state = dict(finished=True, tables=dict(carry=a, scale=b))
        report = scale.gate_evidence(state)
        self.assertEqual((report['common'], report['gain']['interval']), (5, [.25, .25]))
        self.assertAlmostEqual(report['difference_elo'], 190.84850189)
        self.assertEqual(report['paired_elo_interval'], [report['difference_elo']] * 2)
        b[0]['family'] = 'another'
        with self.assertRaisesRegex(ValueError, 'aligned families'):
            scale.gate_evidence(state)

    def test_scale_opening_match_stops_at_exact_training_prefix(self):
        from tools.experiments.core import digest
        from tools.learning.campaign import objects
        from tools.learning.tests.test_lifecycle import MemoryStore
        bank = MemoryStore()
        fixture = FIXTURE / 'selfplay.shard'
        bank['data.bin'] = fixture.read_bytes()
        manifest = objects.save(bank, 'data.json', dict(prefix=1, shards=[
            dict(key='data.bin', sha256=digest(bank['data.bin']))]))
        _, records = shards.read(fixture)
        candidate_keys = {k.tobytes() for k in shards.keys(records)}
        with tempfile.TemporaryDirectory() as output:
            hits, counts = scale.training_path_matches(bank, {'scale': manifest}, candidate_keys, Path(output))
        self.assertEqual(hits, {shards.keys(records[:1])[0].tobytes()})
        self.assertEqual(counts['scale'], dict(prefix=1, path_inputs_matched=1))

    def test_fixed_comparison_uses_all_three_blocks_and_common_families(self):
        from tools.learning.campaigns import msh556_stage4 as stage4
        blocks = []
        for offset in (0, 64, 128):
            tables = {}
            for name, scores in [('carry', [0, .5]), ('matched', [.5, .5]), ('full', [1, .5])]:
                tables[name] = [dict(i=i, family=str(i), opening=str(i), source=('human', 'legal')[i % 2],
                                     scores=scores, pair_score=sum(scores) / 2, configuration_sha256=name) for i in range(offset, offset + 64)]
            blocks.append(dict(first=offset, end=offset + 64, tables=tables, protocol={'clock': '60+0.6'}))
        with self.assertRaisesRegex(ValueError, 'three planned blocks'):
            stage4.fixed_evidence(blocks[:2])
        blocks[0]['tables']['matched'][0]['pair_score'] = None
        result = stage4.fixed_evidence(blocks)
        self.assertEqual((result['common'], result['total_pairs'], result['confirmation_candidate']), (191, 576, 'full'))
        contrasts = result['contrasts']
        for name, expected in [('matched_minus_carry', .25), ('full_minus_matched', .25), ('full_minus_carry', .5)]:
            self.assertEqual((contrasts[name]['common'], contrasts[name]['gain']['score']), (191, expected))
        blocks[2]['protocol']['clock'] = '10+0.1'
        with self.assertRaisesRegex(ValueError, 'different experimental settings'):
            stage4.fixed_evidence(blocks)
        blocks[2]['protocol']['clock'] = '60+0.6'
        blocks[2]['tables']['carry'][0]['configuration_sha256'] = 'another configuration'
        with self.assertRaisesRegex(ValueError, 'different match configurations'):
            stage4.fixed_evidence(blocks)
        blocks[2]['tables']['carry'][0]['configuration_sha256'] = 'carry'
        blocks[-1]['tables']['carry'][0]['family'] = 'another'
        with self.assertRaisesRegex(ValueError, 'aligned'):
            stage4.fixed_evidence(blocks)

    def test_archived_partitions_cannot_be_mixed(self):
        with tempfile.TemporaryDirectory() as output:
            shard = str(FIXTURE / 'selfplay.shard')
            with self.assertRaisesRegex(ValueError, 'original family'):
                fit.fit(dict(width=16, shards=[shard], validation_shards=[shard]), output)
