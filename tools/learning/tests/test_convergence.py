import tempfile
import unittest
from pathlib import Path

import torch

from tools.learning import lifecycle, network, trainer
from tools.learning.bootstrap import convergence as c
from tools.learning.tests.test_training import make_dataset


class ConvergenceTests(unittest.TestCase):
    def test_exact_continuation_across_interruption_and_rate_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = make_dataset(root / 'datasets')
            config = trainer.configuration(dict(dataset=data, seed=555, threads=1, batch_size=3,
                                                 width=8, epochs=3, patience=0, defer_test=True))
            result = trainer.train(root, config)
            identity = result['training_id']
            spec, start = lifecycle.read_checkpoint(root, identity, 3)
            datasets = trainer.dataset_lineage(root / 'datasets', config)
            split = trainer.load_split(datasets, 'train', config['outcome_weight'])
            m, opt = c.restore(config, start)
            c.train_epoch(config, start, m, opt, split, config['learning_rate'])
            _, expected = lifecycle.read_checkpoint(root, identity, 6)
            for key in ('model', 'optimizer', 'rng', 'step', 'epoch', 'offset'):
                self.assertTrue(lifecycle._same_state(start[key], expected[key]), key)
            linked = spec | {'continuation': {'parent': identity}}
            lifecycle.save_checkpoint(root, linked, start)
            linked_id = c.digest(c.encode(linked))
            _, restored = lifecycle.read_checkpoint(root, linked_id, 6)
            other, other_opt = c.restore(config, restored)
            c.train_epoch(config, start, m, opt, split, .0003)
            c.train_epoch(config, restored, other, other_opt, split, .0003)
            self.assertTrue(lifecycle._same_state(start, restored))
            self.assertEqual(network.export(m), network.export(other))
            self.assertEqual(opt.param_groups[0]['lr'], .0003)

    def test_bounded_request_cannot_mislabel_later_work(self):
        self.assertEqual(c.bounded_latest(60, 80, 829, 87*829), 80*829)
        self.assertEqual(c.bounded_latest(60, 100, 829, 87*829), 87*829)
        with self.assertRaisesRegex(ValueError, 'advance'):
            c.bounded_latest(60, 60, 829, None)

    def test_fast_monitor_is_export_exact(self):
        model = network.Network(64)
        torch.manual_seed(445)
        with torch.no_grad():
            for p in model.parameters():
                p.uniform_(-20, 20)
        inputs = torch.randint(0, network.FEATURES+1, (190, 2, 32)).short()
        expected = network.quantized_predictor(model)(inputs)
        self.assertTrue(torch.equal(c.exported_scores(network.export(model), inputs), expected))

    def test_plateau_reduces_rate_and_preserves_a_recovered_trend(self):
        sched = dict(position=0, blocks=0, weak=0, done=None, rate=c.RATES[0])
        def block(values):
            for v in values:
                result = c.advance('scheduled', sched, torch.full((5,),v,dtype=torch.float64))
            return result
        block([.01]*20)
        self.assertEqual(block([.01]*20)['next_rate'], .0001)
        self.assertTrue(block([.01-i*.00001 for i in range(20)])['useful'])
        self.assertIsNone(sched['done'])
        for _ in range(4):
            block([.01]*20)
        self.assertEqual(sched['done'],'plateau')
