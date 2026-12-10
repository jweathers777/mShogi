"""Modular sparse network of the generic learned evaluator and its v2 wire format.

The float model works in centipawns with lanes in [0, 1]. Each component is
selected independently: width, activation, linear bypass, royal (input)
buckets and output buckets. `export` writes the exact little-endian bytes that
`crates/mshogi-search/src/learned.rs` loads; `integer_scores` is the exact
integer reference of the native readout.
"""
import struct

import numpy as np
import torch
from torch import nn

MAGIC = b'MSHNNUE\0'
VERSION = 2
FIRST_SCALE = 127
HEAD_SCALE = 64
BYPASS_SCALE = 64
OUTPUT_LIMIT = 20_000
ACTIVATIONS = ('crelu', 'screlu')
HEADER = struct.Struct('<8s8I2H')
I16 = (1 << 15) - 1
I32 = (1 << 31) - 1
MAX_INPUTS = 1 << 17
MAX_BUCKETS = 64
MAX_BYTES = 64 << 20


class Template(nn.Module):
    def __init__(self, *, inputs, max_active, profile, feature_map, width, activation='crelu',
                 royal_buckets=1, output_buckets=1, bypass=False):
        super().__init__()
        if activation not in ACTIVATIONS:
            raise ValueError(f'activation must be one of {ACTIVATIONS}')
        if not (1 <= width <= 1024 and 1 <= royal_buckets <= MAX_BUCKETS
                and 1 <= output_buckets <= MAX_BUCKETS and 1 <= max_active <= inputs <= MAX_INPUTS):
            raise ValueError('invalid template dimensions')
        self.inputs, self.max_active, self.width = inputs, max_active, width
        self.profile, self.feature_map, self.activation = profile, feature_map, activation
        self.royal_buckets, self.output_buckets, self.has_bypass = royal_buckets, output_buckets, bypass
        self.pad = royal_buckets * inputs
        self.rows = nn.EmbeddingBag(self.pad + 1, width, mode='sum', padding_idx=self.pad)
        self.bias = nn.Parameter(torch.zeros(width))
        self.head = nn.Parameter(torch.zeros(output_buckets, 2 * width))
        self.head_bias = nn.Parameter(torch.zeros(output_buckets))
        self.bypass = (nn.EmbeddingBag(self.pad + 1, output_buckets, mode='sum', padding_idx=self.pad)
                       if bypass else None)
        with torch.no_grad():
            self.rows.weight.uniform_(-0.05, 0.05)
            self.rows.weight[self.pad].zero_()
            self.head.uniform_(-8, 8)
            if self.bypass is not None:
                self.bypass.weight.zero_()

    def shape(self):
        return dict(inputs=self.inputs, width=self.width, activation=self.activation,
                    royal_buckets=self.royal_buckets, output_buckets=self.output_buckets,
                    bypass=self.has_bypass, max_active=self.max_active)

    def forward(self, inputs, buckets):
        """`inputs` is [batch, 2, k] mover-first bucketed indices padded with `pad`."""
        bags = inputs.reshape(-1, inputs.shape[-1]).to(torch.int64)
        lanes = (self.rows(bags) + self.bias).clamp(0, 1)
        if self.activation == 'screlu':
            lanes = lanes * lanes
        lanes = lanes.reshape(-1, 2 * self.width)
        buckets = buckets.to(torch.int64)
        out = (lanes * self.head[buckets]).sum(1) + self.head_bias[buckets]
        if self.bypass is not None:
            p = self.bypass(bags).reshape(-1, 2, self.output_buckets)
            pick = buckets[:, None]
            out = out + p[:, 0].gather(1, pick).squeeze(1) - p[:, 1].gather(1, pick).squeeze(1)
        return out

    def limits(self):
        """Float bounds that make every reachable integer sum safe."""
        first = (I16 // (self.max_active + 1)) // FIRST_SCALE
        peak = FIRST_SCALE ** (2 if self.activation == 'screlu' else 1)
        head = min(I16, I32 // (self.width * peak)) // HEAD_SCALE
        bypass = (I32 // self.max_active) // BYPASS_SCALE
        return first, head, bypass

    @torch.no_grad()
    def constrain(self):
        first, head, bypass = self.limits()
        self.rows.weight.clamp_(-first, first)
        self.bias.clamp_(-first, first)
        self.head.clamp_(-head, head)
        self.head_bias.clamp_(-(I32 // self.divisor()), I32 // self.divisor())
        if self.bypass is not None:
            self.bypass.weight.clamp_(-bypass, bypass)

    def divisor(self):
        return FIRST_SCALE ** (2 if self.activation == 'screlu' else 1) * HEAD_SCALE


def _round(tensor, scale, bits):
    scaled = tensor.detach().to(dtype=torch.float64, device='cpu') * scale
    rounded = torch.copysign(scaled.abs().add(0.5).floor(), scaled)
    lower, upper = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    if not torch.all(torch.isfinite(rounded) & (rounded >= lower) & (rounded <= upper)):
        raise ValueError('nonfinite or out-of-range model parameter')
    return rounded.to(torch.int64).numpy()


def integers(model):
    """Exact integer parameters of the export."""
    parts = dict(
        rows=_round(model.rows.weight[:model.pad], FIRST_SCALE, 16),
        bias=_round(model.bias, FIRST_SCALE, 16),
        bypass=(_round(model.bypass.weight[:model.pad], BYPASS_SCALE, 32)
                if model.bypass is not None else np.zeros((0,), np.int64)),
        head=_round(model.head, HEAD_SCALE, 16),
        head_bias=_round(model.head_bias, model.divisor(), 32),
    )
    return model.shape(), model.profile, model.feature_map, parts


def encode(shape, profile, feature_map, parts):
    """Little-endian v2 bytes from integer parts."""
    head = HEADER.pack(MAGIC, VERSION, shape['inputs'], shape['width'],
                       ACTIVATIONS.index(shape['activation']), shape['royal_buckets'],
                       shape['output_buckets'], int(shape['bypass']), shape['max_active'],
                       len(profile.encode()), len(feature_map.encode()))
    payload = b''.join([
        np.asarray(parts['rows'], '<i2').tobytes(), np.asarray(parts['bias'], '<i2').tobytes(),
        np.asarray(parts['bypass'], '<i4').tobytes(), np.asarray(parts['head'], '<i2').tobytes(),
        np.asarray(parts['head_bias'], '<i4').tobytes()])
    data = head + profile.encode() + feature_map.encode() + payload
    decode(data)  # apply the native loader's checks before anything is published
    return data


def export(model):
    return encode(*integers(model))


def decode(data):
    """Parse and bound-check v2 bytes exactly as the native loader does."""
    if len(data) < HEADER.size or len(data) > MAX_BYTES:
        raise ValueError('truncated or oversized model')
    (magic, version, inputs, width, activation, royal, out, bypass, max_active,
     profile_len, map_len) = HEADER.unpack_from(data)
    if magic != MAGIC or version != VERSION or activation > 1 or bypass > 1:
        raise ValueError('unsupported model header')
    if not (1 <= width <= 1024 and 1 <= royal <= MAX_BUCKETS and 1 <= out <= MAX_BUCKETS
            and 1 <= max_active <= inputs <= MAX_INPUTS):
        raise ValueError('invalid model dimensions')
    at = HEADER.size
    profile = data[at:at + profile_len].decode()
    feature_map = data[at + profile_len:at + profile_len + map_len].decode()
    at += profile_len + map_len
    counts = [('rows', '<i2', royal * inputs * width), ('bias', '<i2', width),
              ('bypass', '<i4', royal * inputs * out if bypass else 0),
              ('head', '<i2', out * 2 * width), ('head_bias', '<i4', out)]
    if len(data) != at + sum(np.dtype(t).itemsize * n for _, t, n in counts):
        raise ValueError('invalid model payload length')
    parts = {}
    for name, dtype, n in counts:
        parts[name] = np.frombuffer(data, dtype, n, at).astype(np.int64)
        at += np.dtype(dtype).itemsize * n
    shape = dict(inputs=inputs, width=width, activation=ACTIVATIONS[activation], royal_buckets=royal,
                 output_buckets=out, bypass=bool(bypass), max_active=max_active)
    rows = parts['rows'].reshape(royal, inputs, width)
    top = -np.sort(-np.abs(rows), axis=1)[:, :max_active].sum(1)
    if (top + np.abs(parts['bias'])).max() > I16:
        raise ValueError('model accumulator can overflow')
    if bypass:
        b = -np.sort(-np.abs(parts['bypass'].reshape(royal, inputs, out)), axis=1)[:, :max_active].sum(1)
        if b.max() > I32:
            raise ValueError('model bypass can overflow')
    peak = FIRST_SCALE ** (2 if activation else 1)
    if (np.abs(parts['head'].reshape(-1, width)).sum(1) * peak).max() > I32:
        raise ValueError('model head can overflow')
    return shape, profile, feature_map, parts


def integer_scores(data, cases):
    """Exact native scores. Each case is (mover_inputs, opponent_inputs, output_bucket)
    with bucketed indices."""
    shape, _, _, parts = decode(data)
    width, out = shape['width'], shape['output_buckets']
    rows = parts['rows'].reshape(-1, width)
    head = parts['head'].reshape(out, 2, width)
    bypass = parts['bypass'].reshape(-1, out) if shape['bypass'] else None
    power = 2 if shape['activation'] == 'screlu' else 1
    divisor = FIRST_SCALE ** power * HEAD_SCALE
    scores = []
    for mover, opponent, bucket in cases:
        total = int(parts['head_bias'][bucket])
        for half, active in enumerate((mover, opponent)):
            lanes = np.clip(parts['bias'] + rows[list(active)].sum(0), 0, FIRST_SCALE)
            total += int((lanes ** power * head[bucket, half]).sum())
        if bypass is not None:
            diff = int(bypass[list(mover), bucket].sum()) - int(bypass[list(opponent), bucket].sum())
            total += diff * (divisor // BYPASS_SCALE)
        rounded = (abs(total) + divisor // 2) // divisor * (1 if total >= 0 else -1)
        scores.append(max(-OUTPUT_LIMIT, min(rounded, OUTPUT_LIMIT)))
    return scores
