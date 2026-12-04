"""Reserve game-derived and seeded development roots without opening any final-test shard."""

from concurrent.futures import ThreadPoolExecutor
import gzip

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, generate
from . import catalog, generation

PREFIX = "convergence-v1"
HUMAN_SHA = "c247f82399a3569bf2401a071a70418063b71f1a6f8d8944ae1031473f8b86b2"


def families(old, new):
    # Link stored family representatives as well as root/prefix transpositions.
    parents = {}

    def leader(node):
        while node in parents:
            node = parents[node]
        return node

    for row in old + new:
        nodes = [leader(row["root"]), leader(row["prefix"])]
        if row.get("family"):
            nodes.append(leader(row["family"]))
        smallest = min(nodes)
        for node in nodes:
            if node != smallest:
                parents[node] = smallest
    for row in old + new:
        row["family"] = leader(row["prefix"])
    return {r["family"] for r in old}


def forbidden_samples(store, starts, wanted):
    import mshogi_learning as native

    forbidden = set()
    observed = 0

    def read(start):
        return generation.load_chunk(store, start)

    # Finite groups bound memory and GCS reads while replaying all original samples.
    with ThreadPoolExecutor(8) as pool:
        for first in range(0, len(starts), 256):
            chunk_starts = range(first, min(first + 256, len(starts)), generation.CHUNK)
            for offset, chunk in zip(
                chunk_starts, pool.map(read, chunk_starts), strict=True
            ):
                for index, row in zip(
                    range(offset, min(offset + generation.CHUNK, len(starts))),
                    chunk,
                    strict=True,
                ):
                    if row["index"] != index:
                        raise ValueError("missing or duplicated original game")
                    opening = starts[index]
                    if row["opening_id"] != opening["id"]:
                        raise ValueError("original game and opening differ")
                    game = row["game"]
                    histories = [
                        dict(moves=opening["moves"] + game["moves"][: r["ply"]])
                        for r in game["samples"]
                    ]
                    values = native.encode_roots(histories) if histories else []
                    for sample, value in zip(game["samples"], values, strict=True):
                        if list(value) != sample["inputs"]:
                            raise ValueError(
                                "stored sample disagrees with native history replay"
                            )
                        key = generate.input_key(value).hex()
                        if key in wanted:
                            forbidden.add(key)
                        observed += 1
    return forbidden, observed


def reserve(store, cfg):
    previous = generation.load_catalog(store, cfg)
    if len(previous["starts"]) != 32768 or len(previous["qualification"]) != 3600:
        raise ValueError("expected complete frozen Chess catalog")
    raw = store.get(f"{PREFIX}/game-openings.json.gz")
    if digest(raw) != HUMAN_SHA:
        raise ValueError("unrecognized human coordinate archive")
    human = decode(gzip.decompress(raw))
    games = [dict(id=f"human-{i}", moves=m) for i, m in enumerate(human["moves"])]
    with ThreadPoolExecutor(4) as pool:
        seeded = [
            dict(id=f"legal-new-{i}", moves=m)
            for i, m in enumerate(
                pool.map(
                    catalog.random_start, ((733711000 + i, 16) for i in range(1700))
                )
            )
            if m
        ]
    old = [
        dict(r)
        for key in ("qualification", "development", "performance", "exposed", "starts")
        for r in previous[key]
    ] + catalog.tactical_roots()
    for r in old:
        # Tactical and exposed synthetic labels do not imply shared roots.
        if r.get("family", "").startswith("tactic-"):
            r.pop("family")
    new = games + seeded
    catalog.annotate(old)
    catalog.annotate(new)
    banned = families(old, new)
    used = {r["root"] for r in old}
    short = {r["root"] for r in old if 0 < len(r.get("moves", [])) < 8}
    eligible = []
    for group in generate.batches(new, 128):
        histories = (dict(moves=r["moves"][:n]) for r in group for n in range(1, 8))
        aliases = iter(catalog.identities(histories))
        for r in group:
            hits = short.intersection(next(aliases) for _ in range(7))
            if r["family"] not in banned and r["root"] not in used and not hits:
                eligible.append(r)
    forbidden, seen = forbidden_samples(
        store, previous["starts"], {r["root"] for r in eligible}
    )
    eligible.sort(key=lambda r: digest(encode(["cv-fresh-v1", r["id"], r["moves"]])))
    accepted = {"human": [], "legal": []}
    target = {
        "human": 198,
        "legal": 218,
    }  # 182/202 main and 16 source-matched spares each.
    for r in eligible:
        source = r["id"].split("-")[0]
        if (
            len(accepted[source]) == target[source]
            or r["root"] in forbidden
            or r["family"] in banned
        ):
            continue
        score = catalog.screen(r)
        if score is not None:
            accepted[source].append(catalog.clean(r | {"screen_score": score}))
            banned.add(r["family"])
        if all(len(accepted[k]) == target[k] for k in target):
            break
    if any(len(accepted[k]) != target[k] for k in target):
        raise ValueError(
            f"insufficient fresh families: {[len(v) for v in accepted.values()]}"
        )
    blocks = []
    for i in range(2):
        rows = (
            accepted["human"][i * 91 : (i + 1) * 91]
            + accepted["legal"][i * 101 : (i + 1) * 101]
        )
        blocks.extend(sorted(rows, key=lambda r: digest(encode(["cv-order", r["id"]]))))
    spares = accepted["human"][182:] + accepted["legal"][202:]
    result = dict(
        development=blocks + spares,
        parent_catalog=cfg["openings_sha256"],
        human_archive=human["archive_sha256"],
        inputs_replayed=seen,
        excluded_matching_inputs=len(forbidden),
        protected_formal=len(previous["qualification"]),
    )
    packed = gzip.compress(encode(result), mtime=0)
    key = f"{PREFIX}/fresh-openings-v2.json.gz"
    assets.put(store, key, packed)
    info = dict(
        openings_key=key,
        openings_sha256=digest(packed),
        blocks=2,
        human=182,
        legal=202,
        spares=len(spares),
        replayed=seen,
        input_hits=len(forbidden),
    )
    assets.put(store, f"{PREFIX}/catalog-v2.json", encode(info))
    return info
