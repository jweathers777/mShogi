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


def reserve(store, cfg, work, slot):
    if cfg["tasks"] != 1 or slot:
        raise ValueError("registration has a single ordered result")
    prev = GCSStore(common.STORE)
    decision = common.fetch(
        prev,
        dict(
            key="development-decision.json",
            sha256=campaign.APPROVED["previous_decision"],
        ),
    )
    if (
        decision["dataset"] != campaign.APPROVED["dataset"]
        or decision["formal_games"] != 0
    ):
        raise ValueError("campaign ancestry differs")
    prior_res = common.fetch(prev, decision["reservation"])
    old_banks = {k: common.fetch(prev, ref) for k, ref in prior_res["banks"].items()}
    cohort = common.fetch(prev, prior_res["cohort"])
    old, past, protected, legacy_res, _ = previous.prior_evidence(common.original())
    roles = pv_labels.inputs(common.original(), legacy_res["aliases"])
    protected.update(common.fetch(prev, prior_res["protected"]))
    protected.update(get(prev, "supply/reserved-successors.json.gz")["keys"])
    for i in range(0, 256, 16):
        for row in get(prev, supply.candidate_key("sealed-aliases", i)):
            protected.update(s["key"] for s in row["samples"])
    coverage = []
    for i in range(HISTORY_TASKS):
        h = get(store, f"history/{i}.json.gz")
        protected.update(h["keys"])
        coverage.extend(h["subjects"])
    previous_samples = set()
    basis = common.fetch(prev, decision["corpus"])
    # Only these referenced study trajectories may be inspected. Sealed aliases suffice.
    for ref in basis["suppliers"]:
        if not ref["key"].startswith(("supply/old/", "supply/self/")):
            raise ValueError("unexpected study supplier")
        data = common.fetch(prev, ref)
        for g in data["games"]:
            row = g["opening"]
            previous_samples.update(s["key"] for s in g["samples"])
            if row["role"] == "validation":
                moves = g["game"]["moves"]
                protected.update(
                    previous.trajectory_keys(
                        {"moves": row["moves"]}, moves, list(range(len(moves) + 1))
                    )
                )
    raw_banks = [r for rows in old_banks.values() for r in rows]
    historical = past + old["qualification"] + old["starts"] + raw_banks
    retained = [
        dict(
            o,
            origin="old-" + o["source"],
            family=o["cluster"],
            stable_family=o["family"],
        )
        for o in cohort
    ]
    candidates = []
    for month, data in [
        ("2013-02", get(prev, "inputs/human-feb-16384.json.gz")),
        (
            "2013-03",
            common.fetch(
                store, dict(key="inputs/march.json.gz", sha256=campaign.MARCH)
            ),
        ),
    ]:
        candidates.extend(
            dict(id=f"human-{month}-leaf-{i}", moves=m, source="human", origin=month)
            for i, m in enumerate(data["moves"])
        )
    for i in range(POOL_TASKS):
        candidates.extend(get(store, f"pool/legal-{i}.json.gz"))
    for rows in (historical, retained, candidates):
        catalog.annotate(rows)
    stable = [r["family"] for r in old["starts"]]
    fresh_openings.families(historical + retained, candidates)
    old_families = {r["family"] for r in historical}
    forbidden = {r["family"] for r in past + old["qualification"] + raw_banks}
    role_by = defaultdict(set)
    for orig, op in zip(stable, old["starts"], strict=True):
        role_by[op["family"]].add(pv_data.data_role(orig))
    used = set()
    grouped = defaultdict(list)
    for o in sorted(
        retained, key=lambda o: campaign.rank("retained", o["family"], o["id"])
    ):
        family = o["family"]
        if (
            o["role"] != "train"
            or family in used
            or family in forbidden
            or role_by[family] != {pv_data.TRAIN}
        ):
            continue
        o["cluster"] = family
        used.add(family)
        grouped[o["source"]].append(o)
    n = min(len(grouped["book"]), len(grouped["legal"]))
    train = [
        x
        for ab in zip(grouped["book"][:n], grouped["legal"][:n], strict=True)
        for x in ab
    ]
    short = {op["root"] for op in historical if 0 < len(op.get("moves", [])) < 8}
    candidates.sort(
        key=lambda o: (
            int(o["origin"] == "2013-03"),
            campaign.rank("new-root", o["id"]),
        )
    )
    pools = defaultdict(list)
    counts = Counter()
    for o in candidates:
        s = o["source"]
        if (
            len(pools[s]) >= sum(QUOTAS.values()) + 6016
            or o["family"] in old_families
            or o["family"] in used
        ):
            continue
        if any(
            k in protected or bytes.fromhex(k) in roles or k in previous_samples
            for k in (o["root"], o["prefix"])
        ):
            continue
        if any(
            k in short
            for k in catalog.identities({"moves": o["moves"][:i]} for i in range(1, 8))
        ):
            continue
        if len(pools[s]) < sum(QUOTAS.values()):
            score = catalog.screen(o)
            if score is None:
                continue
            o["screen_score"] = score
        used.add(o["family"])
        pools[s].append(o)
        counts[o["origin"]] += 1
    banks = {}

    def take(name, n):
        if any(len(pools[s]) < n for s in ("human", "legal")):
            raise ValueError(f"insufficient fresh families for {name}")
        rows = [
            dict(o, role=name, cluster=o["family"])
            for ab in zip(pools["human"][:n], pools["legal"][:n], strict=True)
            for o in ab
        ]
        for s in ("human", "legal"):
            del pools[s][:n]
        banks[name] = rows

    for name, n in QUOTAS.items():
        take(name, n)
    hold = [o for rows in banks.values() for o in rows]
    child = corpus.successors(hold)
    roots = {key for o in hold for key in (o["root"], o["prefix"])}
    protected.update(child | roots)
    take("fresh", min(6016, len(pools["human"]), len(pools["legal"])))
    banks["retained"] = train
    refs = {
        s: common.save(store, f"banks/{s}.json.gz", rows) for s, rows in banks.items()
    }
    fp = common.save(store, "prior-play.json.gz", coverage)
    masks = common.save(store, "protected.json.gz", sorted(protected))
    historical_inputs = common.save(
        store, "past-study-keys.json.gz", sorted(previous_samples)
    )
    protected_openings = (
        past
        + old["qualification"]
        + raw_banks
        + hold
        + [r for r in old["starts"] if role_by[r["family"]] != {pv_data.TRAIN}]
    )
    protected_roots = {
        key for o in protected_openings for key in (o["root"], o["prefix"])
    }
    starts_ref = common.save(store, "protected-roots.json.gz", sorted(protected_roots))
    collected = {r["family"] for r in train}
    clean_clusters = {
        f: o["family"]
        for f, o in zip(stable, old["starts"], strict=True)
        if role_by[o["family"]] == {pv_data.TRAIN}
        and o["family"] not in forbidden
        and o["family"] not in collected
    }
    old_group = get(prev, "supply/anchor-families.json.gz")
    aliases = defaultdict(set)
    for original, cluster in old_group.items():
        aliases[cluster].add(clean_clusters.get(original))
    safe = {
        k: next(iter(v)) for k, v in aliases.items() if len(v) == 1 and None not in v
    }
    stable_ref = common.save(store, "anchor-clusters.json.gz", safe)
    return common.save(
        store,
        "reservation.json",
        dict(
            approval=campaign.APPROVAL,
            previous=decision["reservation"],
            old_corpus=decision["corpus"],
            banks=refs,
            sizes={s: len(rows) for s, rows in banks.items()},
            historical=legacy_res["aliases"],
            protected=masks,
            past_study=historical_inputs,
            prior_play=fp,
            reserved_search_successors=len(child),
            protected_keys=len(protected),
            historical_masks=len(roles),
            source_counts=dict(counts),
            history_count=len(coverage),
            admitted_retained=len(train),
            anchor_clusters=stable_ref,
            protected_roots=starts_ref,
        ),
    )
