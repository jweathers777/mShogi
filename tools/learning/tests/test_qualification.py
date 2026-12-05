import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, lifecycle, network
from tools.learning.bootstrap import qualified_test
from tools.learning.tests.test_bootstrap import Evidence


class QualificationTests(unittest.TestCase):
    def test_refused_or_incomplete_match_preserves_test_split(self):
        manifest = dict(candidate_generation='candidate')
        for decision in ('H0', None):
            store = Evidence(
                {
                    'formal-plan.json': encode(manifest),
                    'formal-result.json': encode(dict(decision=decision)),
                }
            )
            with patch.object(assets, 'cloud', side_effect=AssertionError), self.assertRaisesRegex(
                ValueError, 'win formal'
            ):
                qualified_test.score(store, None)

    def test_locked_export_is_scored_once_after_qualification(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            remote, store, data = Evidence(), Evidence(), Evidence()
            root = path / 'test-dataset'
            root.mkdir()
            with tempfile.TemporaryDirectory(dir=root) as staging:
                folder = Path(staging)
                writers = {kind: assets.Shards(folder, kind) for kind in assets.KINDS}
                for i in range(3):
                    writers['test'].add(
                        dict(
                            inputs=[[320, 767], [327, 760]],
                            teacher_cp=i * 50,
                            result_to_move=i / 2,
                            family=str(i // 2),
                            game_id='book-' + str(i),
                        )
                    )
                ds = assets.install(
                    folder,
                    root,
                    dict(
                        schema=assets.SCHEMA,
                        parents=[],
                        shards={k: v.flush() for k, v in writers.items()},
                    ),
                )
            assets.publish(root, ds, data)
            parent = lifecycle.save_generation(
                path,
                dict(
                    status='baseline',
                    datasets=[],
                    settings={},
                    match=None,
                    engine_revision='f' * 40,
                    parent_generation=None,
                    candidate_generation=None,
                    model=None,
                ),
                b'elf',
                remote,
            )
            net = network.Network(8)
            spec = dict(config=dict(parent_generation=parent), datasets=[ds])
            tid = digest(encode(spec))
            lifecycle.save_checkpoint(path, spec, dict(step=2048, model=net.state_dict()), remote)
            model, export = lifecycle.save_model(
                path, network.export(net), spec, dict(training_id=tid, checkpoint_step=2048), remote
            )
            identity = dict(sha256=model, export_id=export)
            candidate = dict(
                status='candidate',
                datasets=[ds],
                settings={},
                match=None,
                engine_revision='f' * 40,
                parent_generation=parent,
                candidate_generation=None,
                model=identity,
            )
            cid = lifecycle.save_generation(path, candidate, None, remote)
            plan = dict(candidate_generation=cid, model=model)
            result = dict(decision='H1', candidate_generation=cid)
            qid = lifecycle.save_generation(
                path,
                dict(
                    candidate,
                    status='qualified',
                    candidate_generation=cid,
                    match=dict(result, settings=plan),
                ),
                None,
                remote,
            )
            store['formal-plan.json'] = encode(plan)
            store['formal-result.json'] = encode(dict(result, qualified_generation=qid))
            with patch.object(lifecycle, 'store', return_value=remote), patch.object(
                assets, 'cloud', return_value=data
            ):
                first = qualified_test.score(store, path)
                self.assertEqual(
                    (first['rows'], first['families'], first['model']), (3, 2, identity)
                )
                self.assertEqual(first, decode(store.get('final-test.json')))
                with patch.object(assets, 'cloud', side_effect=AssertionError):
                    self.assertEqual(qualified_test.score(store, path), first)
