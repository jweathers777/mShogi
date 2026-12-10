"""Digest-bound JSON objects in a campaign store."""

import gzip

from tools.experiments.core import decode, digest, encode
from tools.learning import assets


def rank(seed, *values):
    """A deterministic order key that no result can influence."""
    return digest(encode([seed, *values]))


def save(store, key, value):
    """Write a JSON object (gzip for `.gz` keys) and return its reference."""
    raw = encode(value)
    if key.endswith('.gz'):
        raw = gzip.compress(raw, 3, mtime=0)
    assets.put(store, key, raw)
    return dict(key=key, sha256=digest(raw))


def fetch(store, ref):
    """Read the object of a reference and check its digest."""
    raw = store.get(ref['key'])
    if digest(raw) != ref['sha256']:
        raise ValueError(f"incorrect campaign object: {ref['key']}")
    return decode(gzip.decompress(raw) if ref['key'].endswith('.gz') else raw)


def get(store, key):
    """Read an object that no reference binds."""
    raw = store.get(key)
    return decode(gzip.decompress(raw) if key.endswith('.gz') else raw)
