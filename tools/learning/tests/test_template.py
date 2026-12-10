"""Generic learned-evaluation template: export, bounds and Chess feature maps."""
import unittest

import torch

from tools.learning import chess_template, template


def batch(fens, feature_map, output_buckets, pad):
    cases = [chess_template.encode_fen(f, feature_map, output_buckets) for f in fens]
    width = max(len(i) for (m, o), _ in cases for i in (m, o))
    inputs = torch.tensor([[i + [pad] * (width - len(i)) for i in pair] for pair, _ in cases])
    return cases, inputs, torch.tensor([b for _, b in cases])


class TemplateTests(unittest.TestCase):
    def test_export_matches_the_float_model_for_every_component(self):
        fens = chess_template.FIXTURE_FENS
        for feature_map, activation, buckets, bypass in [
            (chess_template.PIECE_SQUARE, 'crelu', 1, False),
            (chess_template.KING_MIRROR_4, 'screlu', 8, True),
        ]:
            torch.manual_seed(3)
            model = chess_template.make(64, feature_map, activation=activation,
                                        output_buckets=buckets, bypass=bypass)
            with torch.no_grad():
                model.bias.fill_(0.4)
                model.head.mul_(10)
                if bypass:
                    model.bypass.weight.normal_(0, 50)
                    model.bypass.weight[model.pad].zero_()
            model.constrain()
            cases, inputs, out = batch(fens, feature_map, buckets, model.pad)
            with torch.no_grad():
                expected = model(inputs, out)
            exact = template.integer_scores(template.export(model),
                                            [(m, o, b) for (m, o), b in cases])
            for e, x in zip(expected.tolist(), exact, strict=True):
                # Weight rounding moves each lane by at most half a unit.
                self.assertLess(abs(e - x), 8, (feature_map, e, x))

    def test_constrained_weights_cannot_overflow_any_reachable_sum(self):
        model = chess_template.make(512, chess_template.KING_MIRROR_4, activation='screlu',
                                    output_buckets=8, bypass=True)
        with torch.no_grad():
            for p in model.parameters():
                p.fill_(1e6)
        model.constrain()
        shape, _, _, parts = template.decode(template.export(model))
        self.assertEqual(shape['max_active'], 32)
        self.assertLessEqual(int(abs(parts['rows']).max()) * 33, template.I16)

    def test_loader_rejects_unsafe_and_inconsistent_exports(self):
        shape = dict(inputs=3, width=1, activation='crelu', royal_buckets=1, output_buckets=1,
                     bypass=False, max_active=3)
        parts = dict(rows=[11_000, -11_000, 11_000], bias=[0], bypass=[], head=[1, 1], head_bias=[0])
        with self.assertRaisesRegex(ValueError, 'overflow'):
            template.encode(shape, 'p', 'm', parts)
        template.encode(dict(shape, max_active=2), 'p', 'm', parts)

    def test_rounding_ties_and_clipping_follow_the_native_rule(self):
        shape = dict(inputs=2, width=1, activation='crelu', royal_buckets=1, output_buckets=1,
                     bypass=False, max_active=2)
        # One lane at 127 with head weight 32 gives 4064 = half a centipawn.
        data = template.encode(shape, 'p', 'm', dict(rows=[127, 200], bias=[0], bypass=[],
                                                      head=[32, -32], head_bias=[0]))
        self.assertEqual(template.integer_scores(data, [([0], [], 0), ([], [0], 0), ([1], [], 0)]),
                         [1, -1, 1])

    def test_chess_feature_maps_agree_with_the_native_encoder(self):
        try:
            import mshogi_learning as native
        except ImportError:
            self.skipTest('native learning module not installed')
        roots = [{'fen': f} for f in chess_template.FIXTURE_FENS]
        expected = [chess_template.encode_fen(f, chess_template.PIECE_SQUARE, 1)[0]
                    for f in chess_template.FIXTURE_FENS]
        self.assertEqual([[list(i) for i in pair] for pair in native.encode_roots(roots)], expected)
        mirrored = chess_template.encode_fen('8/8/8/3k4/8/8/8/5K2 w - - 0 1',
                                             chess_template.KING_MIRROR_4, 8)
        # White King on f1: rank bucket 0, files mirrored, so it appears on c1.
        self.assertIn((6 * 0 + 5) * 64 + 2, mirrored[0][0])


if __name__ == '__main__':
    unittest.main()
