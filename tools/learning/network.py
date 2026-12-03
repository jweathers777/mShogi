"""Chess sparse model and the native evaluator's integer wire format."""
import struct

import numpy as np
import torch
from torch import nn

from tools.experiments.core import digest

GAME = 'chess'
PROFILE = 'mshogi.chess.match.v1'
ENCODING = 'mshogi.chess.piece-square-768.v1'
FEATURES = 768
MAX_PIECES = 32
MAX_WIDTH = 1024
MAGIC = b'MSHNNUE\0'
VERSION = 1
FIRST_SCALE = 127
HEAD_SCALE = 64
OUTPUT_SCALE = FIRST_SCALE * HEAD_SCALE
OUTPUT_LIMIT = 20_000
HEADER = struct.Struct('<8s8I2H')


class Network(nn.Module):
    def __init__(self, width):
        super().__init__()
        if type(width) is not int or not 1 <= width <= MAX_WIDTH:
            raise ValueError(f'width must be in [1, {MAX_WIDTH}]')
        self.width = width
        self.rows = nn.EmbeddingBag(FEATURES + 1, width, mode='sum', padding_idx=FEATURES)
        self.bias = nn.Parameter(torch.zeros(width))
        self.head = nn.Linear(2 * width, 1)
        with torch.no_grad():
            self.rows.weight.uniform_(-0.05, 0.05)
            self.rows.weight[FEATURES].zero_()
            self.head.weight.uniform_(-8, 8)
            self.head.bias.zero_()

    def lanes(self, inputs):
        bags = inputs.reshape(-1, inputs.shape[-1]).to(torch.int32)
        return (self.rows(bags) + self.bias).clamp(0, 1).reshape(-1, 2 * self.width)

    def forward(self, inputs):
        return self.head(self.lanes(inputs)).squeeze(1)

    @torch.no_grad()
    def constrain(self):
        for parameter, scale, bits in self.export_parameters():
            limit = (1 << (bits - 1)) - 1
            # Use integral float bounds so float32 cannot round a clamp limit outward.
            parameter.clamp_(-(limit // scale), limit // scale)

    def export_parameters(self):
        return ((self.rows.weight[:FEATURES], FIRST_SCALE, 16), (self.bias, FIRST_SCALE, 16),
                (self.head.weight.flatten(), HEAD_SCALE, 16), (self.head.bias, OUTPUT_SCALE, 32))


class ResidualNetwork(Network):
    """Eight clipped interactions between the mover and opponent transformer lanes."""
    def __init__(self, width):
        super().__init__(width)
        self.hidden = nn.Linear(2 * width, 8)
        self.residual = nn.Linear(8, 1, bias=False)
        nn.init.zeros_(self.residual.weight)

    def forward(self, inputs):
        lanes = self.lanes(inputs)
        return (self.head(lanes) + self.residual(self.hidden(lanes).clamp(0, 1))).squeeze(1)

    def export_parameters(self):
        return (*super().export_parameters(), (self.hidden.weight, FIRST_SCALE, 16),
                (self.hidden.bias, FIRST_SCALE ** 2, 32), (self.residual.weight, HEAD_SCALE, 16))


def make_network(width, topology):
    if topology == 'linear':
        return Network(width)
    if topology == 'residual8':
        return ResidualNetwork(width)
    raise ValueError(f'unknown topology {topology}')


def _round_integer(tensor, scale, bits):
    scaled = tensor.detach().to(dtype=torch.float64, device='cpu') * scale
    rounded = torch.copysign(scaled.abs().add(0.5).floor(), scaled)
    lower, upper = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    if not torch.all(torch.isfinite(rounded) & (rounded >= lower) & (rounded <= upper)):
        raise ValueError('nonfinite or out-of-range model parameter')
    return rounded.to(torch.int32)


def export(model):
    if isinstance(model, ResidualNetwork):
        raise ValueError('the nonlinear comparison requires an admitted native format')
    parts = []
    for tensor, scale, bits in model.export_parameters():
        values = _round_integer(tensor, scale, bits).numpy()
        parts.append(values.astype('<i2' if bits == 16 else '<i4').tobytes())
    payload = b''.join(parts)
    profile, encoding = PROFILE.encode(), ENCODING.encode()
    return HEADER.pack(MAGIC, VERSION, FEATURES, model.width, FIRST_SCALE, HEAD_SCALE,
                       OUTPUT_SCALE, OUTPUT_LIMIT, len(payload), len(profile), len(encoding)) + profile + encoding + payload


def read_model(data):
    """Decode the exact little-endian bytes as the Rust loader will do."""
    if len(data) < HEADER.size:
        raise ValueError('truncated model header')
    (magic, version, features, width, first_scale, head_scale, output_scale, limit,
     length, profile_len, encoding_len) = HEADER.unpack_from(data)
    if (magic, version, features, first_scale, head_scale, output_scale, limit) != (
            MAGIC, VERSION, FEATURES, FIRST_SCALE, HEAD_SCALE, OUTPUT_SCALE, OUTPUT_LIMIT):
        raise ValueError('unsupported model header')
    profile_end = HEADER.size + profile_len
    encoding_end = profile_end + encoding_len
    if data[HEADER.size:profile_end] != PROFILE.encode() or data[profile_end:encoding_end] != ENCODING.encode():
        raise ValueError('incompatible model profile or encoding')
    if (not 1 <= width <= MAX_WIDTH or length != 2 * (FEATURES + 3) * width + 4
            or len(data) != encoding_end + length):
        raise ValueError('invalid model dimensions or payload length')
    weights = np.frombuffer(data, dtype='<i2', count=(FEATURES + 3) * width, offset=encoding_end)
    bias, = struct.unpack_from('<i', data, len(data) - 4)
    rows_end = FEATURES * width
    rows = torch.from_numpy(weights[:rows_end].astype(np.int32)).reshape(FEATURES, width)
    first_bias = torch.from_numpy(weights[rows_end:rows_end + width].astype(np.int32))
    head = torch.from_numpy(weights[rows_end + width:].astype(np.int64))
    return rows, first_bias, head, bias


def integer_scores(data, inputs):
    rows, first_bias, head, bias = read_model(data)
    scores = []
    for mover, opponent in inputs:
        lanes = [(rows[indices].sum(dim=0, dtype=torch.int32) + first_bias).clamp(0, FIRST_SCALE)
                 for indices in (mover, opponent)]
        total = (torch.cat(lanes) * head).sum() + bias
        rounded = total.sign() * ((total.abs() + OUTPUT_SCALE // 2) // OUTPUT_SCALE)
        scores.append(int(rounded.clamp(-OUTPUT_LIMIT, OUTPUT_LIMIT)))
    return scores


@torch.no_grad()
def quantized_predictor(model):
    """Batch score the exact integer parameters used in the topology comparison."""
    weights = [_round_integer(t, scale, bits).to(torch.int64)
               for t, scale, bits in model.export_parameters()]
    rows, bias, head, head_bias = weights[:4]
    rows = torch.cat((rows, torch.zeros((1, model.width), dtype=torch.int64)))

    def rounded(x, scale):
        return x.sign() * ((x.abs() + scale // 2) // scale)

    def predict(inputs):
        lanes = (rows[inputs.long()].sum(2) + bias).clamp(0, FIRST_SCALE).flatten(1)
        total = lanes @ head + head_bias
        if isinstance(model, ResidualNetwork):
            hidden, hidden_bias, residual = weights[4:]
            extra = rounded(lanes @ hidden.T + hidden_bias, FIRST_SCALE).clamp(0, FIRST_SCALE)
            total = total + extra @ residual.flatten()
        return rounded(total, OUTPUT_SCALE).clamp(-OUTPUT_LIMIT, OUTPUT_LIMIT)
    return predict


@torch.no_grad()
def synthetic():
    """Small test network whose hand-computed cases include signed ties and clipping."""
    model = Network(64)
    for parameter in model.parameters():
        parameter.zero_()
    model.rows.weight[9, 0] = 2
    model.rows.weight[433, 0] = -2
    model.rows.weight[10, 1:] = 2
    model.rows.weight[11, 1] = 2
    model.rows.weight[12, 1] = 1
    model.bias[1] = -0.5
    model.head.weight[0, 0] = 0.25
    model.head.weight[0, 64] = -0.75
    model.head.bias[0] = 0.25
    model.head.weight[0, 1:64] = 32767 / HEAD_SCALE
    model.head.weight[0, 65:] = -32767 / HEAD_SCALE
    positions = [
        ('7k/8/2n5/8/8/8/1P6/K7 w - - 0 1', [[9, 320, 490, 767], [82, 327, 433, 760]]),
        ('7k/8/2n5/8/8/8/1P6/K7 b - - 0 1', [[82, 327, 433, 760], [9, 320, 490, 767]]),
        ('7k/8/2n5/8/8/8/2P5/K7 w - - 0 1', [[10, 320, 490, 767], [82, 327, 434, 760]]),
        ('7k/8/2n5/8/8/8/2P5/K7 b - - 0 1', [[82, 327, 434, 760], [10, 320, 490, 767]]),
        ('7k/8/2n5/8/8/8/3P4/K7 w - - 0 1', [[11, 320, 490, 767], [82, 327, 435, 760]]),
        ('7k/8/2n5/8/8/8/4P3/K7 w - - 0 1', [[12, 320, 490, 767], [82, 327, 436, 760]]),
        ('7k/8/8/8/8/8/8/K7 w - - 0 1', [[320, 767], [327, 760]]),
    ]
    data = export(model)
    scores = integer_scores(data, [inputs for _, inputs in positions])
    vectors = {'model_sha256': digest(data), 'profile': PROFILE, 'encoding': ENCODING,
               'positions': [dict(fen=fen, inputs=inputs, score_cp=score)
                             for (fen, inputs), score in zip(positions, scores, strict=True)]}
    return data, vectors
