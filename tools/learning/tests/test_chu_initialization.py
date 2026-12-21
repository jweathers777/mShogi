import unittest

import numpy as np

from tools.learning import chu_template as chu
from tools.learning.campaigns import msh2923_analysis as analysis, msh2923_fit as experiment


class InitializationTest(unittest.TestCase):
    def test_schedule_pairs_and_nests_opening_families(self):
        rows = np.zeros(1100 * 3, chu.DTYPE)
        rows['line'] = np.repeat(np.arange(1100), 3)
        seed = experiment.SEEDS[0]
        schedule = experiment.Schedule(rows, seed)
        other = experiment.Schedule(rows, seed)
        for step, n in [(0, 64), (127, 64), (128, 256), (511, 256), (512, 1024), (2047, 1024)]:
            indices = schedule.indices(step)
            self.assertEqual(len(indices), 1024)
            self.assertTrue(np.all(np.isin(rows['line'][indices], schedule.families[:n])))
            np.testing.assert_array_equal(indices, other.indices(step))

    def test_family_area_and_censoring(self):
        values = np.array([[0.25, 0.25], [0.24, 0.24], [0.2, 0.18], [0.16, 0.14]])
        np.testing.assert_allclose(analysis.area(np.full_like(values, 0.5)), 0.5)
        self.assertTrue((analysis.area(values) > analysis.area(values, 1)).all())
        self.assertEqual(analysis.crossing(values.mean(1)), 512 * 1024)
        self.assertIsNone(analysis.crossing(np.full(4, 0.22)))
        self.assertEqual(analysis.crossing(np.full(4, 0.2)), 0)
        self.assertEqual(analysis.paired(values[-1], values[-1])['ci95'], [0.0, 0.0])
