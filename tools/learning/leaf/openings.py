"""Protect earlier evidence and reserve the opening roles before supervised learning."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip

from tools.experiments.core import decode, digest
from tools.experiments.gcp import GCSStore
from tools.learning.bootstrap import catalog, fresh_openings, pv_data, pv_labels
from tools.learning.iteration import common, corpus, openings as previous, supply
from . import campaign

HISTORY_TASKS = 4
POOL_TASKS = 8
QUOTAS = {
    "monitor": 128,
    "panel": 128,
    "development": 192,
    "attribution": 48,
    "spares": 32,
}
BASE = common.EVIDENCE.rsplit("/", 1)[0]


def history(store, cfg, work, slot):
    remote = GCSStore(BASE)
    paths = sorted(
        k
        for task in ("MSH-55.5/", "MSH-55.6/matches/")
        for k in remote.list(task)
        if "/matches/" in k and k.endswith("/report.json.gz")
    )
    if (
        sum(k.startswith("MSH-55.6/") for k in paths) != 960
        or cfg["tasks"] != HISTORY_TASKS
    ):
        raise ValueError("first development campaign's 960 games must be present")

    def replay(key):
        raw = remote.get(key)
        (game,) = decode(gzip.decompress(raw))["games"]
        rec = decode(game["match_record_json"])
        initial = decode(rec["initial_record_json"])
        moves = [
            e["request"]["command"]["move"]
            for e in rec["events"]
            if e["reply"]["rejection"] is None
            and isinstance(e["request"]["command"], dict)
            and "move" in e["request"]["command"]
        ]
        root = {
            "record": {"envelope_version": 2, "game_kind": "chess", "payload": initial}
        }
        hashes = previous.trajectory_keys(root, moves, list(range(len(moves) + 1)))
        return (key, digest(raw), len(moves)), hashes

    subjects, blocked = [], set()
    with ThreadPoolExecutor(12) as executor:
        for record, keys in executor.map(replay, paths[slot::HISTORY_TASKS]):
            subjects.append(record)
            blocked.update(keys)
    return common.save(
        store, f"history/{slot}.json.gz", dict(subjects=subjects, keys=sorted(blocked))
    )


def pool(store, cfg, work, slot):
    if cfg["tasks"] != POOL_TASKS:
        raise ValueError("bad legal seed partition")
    first = campaign.LEGAL_FIRST
    seeds = range(
        first + slot, first + campaign.APPROVED["legal_candidates"], POOL_TASKS
    )
    with ThreadPoolExecutor(3) as executor:
        rows = [
            dict(id=f"legal-leaf-{i}", moves=m, source="legal", origin="fresh-legal")
            for i, m in zip(
                seeds,
                executor.map(catalog.random_start, ((i, 16) for i in seeds)),
                strict=True,
            )
            if m
        ]
    return common.save(store, f"pool/legal-{slot}.json.gz", rows)


def get(store, key):
    raw = store.get(key)
    return decode(gzip.decompress(raw) if key.endswith(".gz") else raw)
