"""Immutable inputs of the approved Chess generation after F1."""

import gzip
from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import GCSStore
from tools.learning import assets

F1 = "36c869f30eae4658a6a36894f7ecb75c66726e28d79a2d1d67d716d50889efbb"
CLASSICAL = "33cf3c461b847826f3b4b0eb22d36f503b0f2677680c6ab253bb9ef4e28b4dfe"
MODEL = "a2124a2b8b00873d2a3916ed66f20d626d32d6221c744fcdb1880271b39a756b"
CLASSICAL_BINARY = "e8b0a16d205ac60e22015f5c957ef5f667c1751ebccd80399f8596b761c19444"
ROOT = assets.BUCKET + "/chess/mshogi.chess.match.v1"
STORE = ROOT + "/sources/self-improvement-556-v1"
OLD = ROOT + "/sources/bootstrap-611137b"
EVIDENCE = "gs://mshogi-experiments-216675633801/runs/MSH-55.6"
APPROVAL = "7226aaaae80883eae197b0052b2003d614494409e3668dab16f52c2a0cd95368"


def rank(*values):
    return digest(encode(["msh556-development-v1", *values]))


def save(store, key, value):
    raw = encode(value)
    if key.endswith(".gz"):
        raw = gzip.compress(raw, 3, mtime=0)
    assets.put(store, key, raw)
    return {"key": key, "sha256": digest(raw)}


def fetch(store, ref):
    raw = store.get(ref["key"])
    if digest(raw) != ref["sha256"]:
        raise ValueError(f"incorrect campaign object: {ref['key']}")
    return decode(gzip.decompress(raw) if ref["key"].endswith(".gz") else raw)


def original():
    return GCSStore(OLD)


def model_bytes(work):
    from tools.learning import lifecycle

    remote = lifecycle.store()
    record = lifecycle.read_generation(work, F1, remote)
    if record["status"] != "qualified" or record["model"]["sha256"] != MODEL:
        raise ValueError("incorrect F1 generation or model")
    _, model = lifecycle.read_model_export(
        work, MODEL, record["model"]["export_id"], remote
    )
    return model
