"""Packed self-play shards against the independent Chess feature encoder."""
import json
import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tools.learning import chess_template as ct, shards

FIXTURE = Path(__file__).resolve().parents[1] / 'fixture'


def fen(record):
    squares, colors, kinds, present = shards.chess_board(record[None])
    board = {}
    for s, c, k, p in zip(squares[0], colors[0], kinds[0], present[0]):
        if p:
            board[int(s)] = ct.KINDS[k].upper() if c == 0 else ct.KINDS[k]
    rows = []
    for rank in range(7, -1, -1):
        row, empty = '', 0
        for file in range(8):
            piece = board.get(rank * 8 + file)
            if piece is None:
                empty += 1
            else:
                row += (str(empty) if empty else '') + piece
                empty = 0
        rows.append(row + (str(empty) if empty else ''))
    return '/'.join(rows) + (' w' if record['side'] == 0 else ' b')


class ShardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header, cls.records = shards.read(FIXTURE / 'selfplay.shard')
        cls.openings = [json.loads(line)['fen']
                        for line in (FIXTURE / 'selfplay-openings.jsonl').read_text().splitlines()]

    def test_first_positions_are_the_opening_boards(self):
        roots = self.records[self.records['ply'] == 0]
        self.assertGreater(len(roots), 3)
        for record in roots:
            opening = self.openings[record['line']]
            self.assertEqual(fen(record), ' '.join(opening.split()[:2]))
            self.assertEqual(record['game'], record['line'])

    def test_vector_decoding_matches_the_independent_encoder(self):
        for feature_map, buckets in ((ct.PIECE_SQUARE, 1), (ct.KING_MIRROR_4, 8)):
            inputs, out = shards.chess_inputs(self.records, feature_map, buckets)
            pad = ct.ROYAL_BUCKETS[feature_map] * ct.INPUTS
            for record, row, bucket in zip(self.records, inputs, out):
                expected, expected_bucket = ct.encode_fen(fen(record), feature_map, buckets)
                self.assertEqual([sorted(i for i in half if i != pad) for half in row.tolist()],
                                 expected)
                self.assertEqual(bucket, expected_bucket)

    def test_results_are_one_game_outcome_for_the_side_to_move(self):
        for game in np.unique(self.records['game']):
            rows = self.records[self.records['game'] == game]
            white = np.where(rows['side'] == 0, rows['result'], 2 - rows['result'])
            self.assertEqual(len(set(white.tolist())), 1)
            self.assertTrue(np.all(np.diff(rows['ply'].astype(int)) > 0))
        stats = shards.statistics(self.records, [self.header])
        self.assertEqual(stats['positions'], self.header['counts']['positions'])
        self.assertEqual(stats['games'], len(np.unique(self.records['game'])))

    def test_datasets_are_prefixes_of_consecutive_shards(self):
        data = (FIXTURE / 'selfplay.shard').read_bytes()
        size = struct.unpack_from('<I', data, 12)[0]
        header = json.loads(data[16:16 + size])
        with tempfile.TemporaryDirectory() as folder:
            def write(name, games):
                text = json.dumps(dict(header, games=games)).encode()
                path = Path(folder) / name
                path.write_bytes(data[:12] + struct.pack('<I', len(text)) + text + data[16 + size:])
                return path
            a, b, c = write('a', [0, 12]), write('b', [12, 24]), write('c', [30, 40])
            _, records = shards.dataset([a, b], 400)
            self.assertEqual(len(records), 400)
            self.assertTrue(np.array_equal(records[:len(self.records)], self.records))
            with self.assertRaisesRegex(ValueError, 'consecutive'):
                shards.dataset([a, c])
            with self.assertRaisesRegex(ValueError, 'only'):
                shards.dataset([a], len(self.records) + 1)


if __name__ == '__main__':
    unittest.main()
