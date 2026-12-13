"""Known Chu identities, rotations and validation failures."""
import unittest
import numpy as np
from tools.learning import chu_template as chu, shards


class ChuInputs(unittest.TestCase):
    def test_origins_royals_and_lion_rights_remain_distinct(self):
        rows = np.zeros(2, chu.DTYPE)
        # Pawn, promoted Pawn, Gold, King, Prince, Lion, promoted Kirin, both protected Lions.
        codes = np.array([1, 22, 7, 11, 31, 20, 32, 40, 41], dtype=np.uint8)
        rows['board'][0, :len(codes)] = codes
        rows['board'][1, ::-1][:len(codes)] = codes + 41
        rows['side'][1] = 1
        self.assertEqual(shards.keys(rows)[0], shards.keys(rows)[1])
        features, phase = shards.inputs(rows, chu.PIECE_SQUARE, 8)
        expected = (codes.astype(np.int64) - 1) * 144 + np.arange(len(codes))
        for i in range(2):
            np.testing.assert_array_equal(np.sort(features[i, 0, :len(codes)]), np.sort(expected))
        self.assertEqual(phase.tolist(), [0, 0])
        rows['board'][0, 0] = 40
        self.assertNotEqual(shards.keys(rows)[0], shards.keys(rows)[1])

    def test_92_pieces_and_invalid_packed_cells(self):
        rows = np.zeros(1, chu.DTYPE)
        rows['board'][0, :92] = 1
        features, buckets = shards.inputs(rows, chu.PIECE_SQUARE, 8)
        self.assertEqual(features.shape, (1, 2, 92))
        self.assertEqual(buckets.item(), 7)
        for square, code in ((92, 1), (0, 83)):
            broken = rows.copy()
            broken['board'][0, square] = code
            with self.assertRaises(ValueError):
                shards.inputs(broken, chu.PIECE_SQUARE, 8)
