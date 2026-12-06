"""Create the ordered, disjoint training/monitor projections from complete supplier shards."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

from tools.experiments.gcp import GCSStore
from tools.learning import assets, network
from tools.learning.iteration import common, corpus as original_data
from . import campaign, quality, supply


def projected(op, full, obs, side):
    game = full["game"]
    ply = obs["ply"]
    prefix = op["moves"] + game["moves"][:ply]
    result = game["first_score_twice"]
    if (
        result is None
        or obs["outcome"] != (2 - result if len(prefix) % 2 else result) / 2
    ):
        raise ValueError("not a real mover-relative outcome")
    if game["moves"][ply] != obs["played"] or len(obs["branches"]) != 2:
        raise ValueError("invalid played move or sibling count")
    root = obs["proposers"][0]["inputs"]
    branches = []
    for b in obs["branches"]:
        shallow, j = b["shallow"], b["judge"]
        st = shallow["tip"]
        if (
            not supply.finite(shallow)
            or not supply.finite(j)
            or st["reason"] is not None
            or j["inputs"] != shallow["inputs"]
            or j["requested"] != [24, supply.DEEP]
            or shallow["requested"] != [12, supply.SHALLOW]
            or j["evaluator"] != common.MODEL
            or shallow["evaluator"] != common.MODEL
            or shallow["score"] != -st["sign"] * st["native_cp"]
        ):
            raise ValueError("pair has an ineligible study projection")
        shared = 0
        for x, y in zip(shallow["pv"], j["pv"]):
            if x != y:
                break
            shared += 1
        branches.append(
            dict(
                move=b["move"],
                tip=st["inputs"],
                child=j["inputs"],
                sign=st["sign"],
                reason=None,
                judge=dict(kind="finite", child_cp=j["score"]),
                shallow_cp=shallow["score"],
                depth=j["depth"],
                shallow_depth=shallow["depth"],
                shared=shared,
                tip_cp=st["native_cp"],
                fallback_tail=j["pv_pieces"] <= 5,
            )
        )
    return dict(
        id=op["id"],
        family=op["cluster"],
        source="legal" if op["source"] == "legal" else "human",
        origin=op["origin"],
        quarter=obs["quarter"],
        side=side,
        root=obs["root"],
        inputs=root,
        ply=ply,
        played=obs["played"],
        outcome=obs["outcome"],
        agreement=obs["agreement"],
        branches=branches,
    )


def breadth(rows, limit):
    groups = defaultdict(list)
    for r in rows:
        groups[r["family"]].append(r)
    ordered = sorted(groups, key=lambda f: campaign.rank("breadth", f))
    for f in ordered:
        groups[f].sort(key=lambda r: campaign.rank("quarter", f, r["quarter"]))
    return [groups[f][n] for n in range(4) for f in ordered if n < len(groups[f])][
        :limit
    ]


def balanced(rows, limit):
    parts = [
        breadth([r for r in rows if r["source"] == s], limit // 2)
        for s in ("human", "legal")
    ]
    return [r for both in zip(*parts) for r in both]


def shadow(rows, count):
    # Largest remainder apportionment on the same fine-grained input source and phase.
    if len(rows) <= count:
        return rows
    strata = defaultdict(list)
    for r in rows:
        strata[(r["origin"], r["quarter"])].append(r)
    quota = {k: len(v) * count // len(rows) for k, v in strata.items()}
    by_residual = sorted(
        strata, key=lambda k: (-(len(strata[k]) * count % len(rows)), k)
    )
    for k in by_residual[: count - sum(quota.values())]:
        quota[k] += 1
    return [
        row
        for k in sorted(strata)
        for row in sorted(
            strata[k], key=lambda x: campaign.rank("thin", x["family"], x["root"])
        )[: quota[k]]
    ]


def describe(rows):
    return dict(
        rows=len(rows),
        families=len({r["family"] for r in rows}),
        source=dict(Counter(r["source"] for r in rows)),
        origin=dict(Counter(r["origin"] for r in rows)),
        phase=dict(Counter(str(r["quarter"]) for r in rows)),
        agreement=sum(r["agreement"] for r in rows),
        distinct_inputs=len(
            {supply.key(b["tip"]) for r in rows for b in r["branches"]}
        ),
        shared_plies=mean(b["shared"] for r in rows for b in r["branches"])
        if rows
        else None,
    )


def exposure(op, source, obs):
    """Include all queried PV states, even when a sibling or proposal failed."""
    history = op["moves"] + source["game"]["moves"][: obs["ply"]]
    keys = set(obs["keys"])
    lines = [(history, p) for p in obs.get("proposers", [])]
    lines.extend((history + [m], p) for m, p in obs.get("alternates", []))
    for b in obs["branches"]:
        lines.extend(
            (history + [b["move"]], b[k])
            for k in ("shallow", "judge", "repeat")
            if k in b
        )
    for root, search in lines:
        keys.update(supply.path_keys(root, search["pv"]))
    return keys


def assemble(store, cfg, work, slot):
    if slot or cfg["tasks"] != 1:
        raise ValueError("one ordered assembly required")
    res = common.fetch(store, cfg["reservation"])
    audit = common.fetch(store, cfg["audit"])
    if audit["reservation"] != cfg["reservation"] or audit["attempts"] > 32000:
        raise ValueError("supply differs from the approved range")
    prev = GCSStore(common.STORE)
    original = common.fetch(prev, res["old_corpus"])
    cap = cfg["size"]
    if cap not in (4096, 8192):
        raise ValueError("unapproved study size")
    prefix = f"study/{cap}"

    def save(name, data):
        return common.save(store, f"{prefix}/{name}.json.gz", data)

    candidates = []
    games = {}
    new = []
    # Prevent reuse of a monitor observation, including on a rejected line.
    held = set()
    protected = set(common.fetch(store, res["protected_roots"])) | set(
        common.fetch(store, res["protected"])
    )
    exposed = set()
    owners = defaultdict(set)

    def fetch(ref):
        return common.fetch(store, ref)

    with ThreadPoolExecutor(5) as pool:
        for data in pool.map(fetch, audit["refs"]):
            bank = data["source"]["bank"]
            for row in data["rows"]:
                op = row["opening"]
                if bank == "fresh":
                    new.append(op)
                    game = row["sources"]["neural"]["game"]
                    games[op["id"]] = dict(game, assigned_split="train")
                for side, source in row["sources"].items():
                    if bank == "monitor":
                        held.update(source["path"])
                    for obs in source["attempts"]:
                        query_keys = exposure(op, source, obs)
                        exposed.update(query_keys)
                        if bank == "monitor":
                            held.update(query_keys)
                        if obs["reason"] != "admitted":
                            continue
                        projected_row = projected(op, source, obs, side)
                        candidates.append((bank, projected_row, obs))
                        for k in obs["keys"]:
                            owners[bank == "monitor", k].add(op["cluster"])
    # A later fresh tranche may transpose into an already frozen source comparison.
    # Its new row must yield to that comparison, without changing either old arm.
    prior = None
    matched_keys = set()
    if cap == 8192:
        prior = common.fetch(store, cfg["small"])
        if prior["size"] != 4096 or prior["reservation"] != cfg["reservation"]:
            raise ValueError("expanded corpus needs the registered midpoint")
        for part in ("archived", "retained"):
            for r in common.fetch(store, prior["data"][part]):
                matched_keys.add((r["side"], r["family"], r["root"]))
    included = defaultdict(list)
    collisions = Counter()
    seen = set()
    observations = defaultdict(list)
    for bank, r, obs in candidates:
        keys = obs["keys"]
        if (
            not protected.isdisjoint(keys)
            or (
                (r["side"], r["family"], r["root"]) not in matched_keys
                and any(len(owners[bank == "monitor", k]) != 1 for k in keys)
            )
            or (bank != "monitor" and not held.isdisjoint(keys))
        ):
            collisions["cross_role_or_family"] += 1
            continue
        position = (r["side"], r["root"])
        if position in seen:
            collisions["duplicate_root"] += 1
            continue
        seen.add(position)
        included[bank, r["side"]].append(r)
        ref = (r["family"], obs)
        observations[bank + "/" + r["side"] + "/" + r["origin"]].append(ref)
        observations[bank + "/" + r["side"]].append(ref)

    def matchkey(r):
        return r["family"], r["quarter"]

    archived = {matchkey(r): r for r in included["retained", "archived"]}
    common_rows = [r for r in included["retained", "neural"] if matchkey(r) in archived]
    matched = balanced(common_rows, 2048)
    data = {
        "archived": [archived[matchkey(r)] for r in matched],
        "retained": matched,
        "monitor": balanced(included["monitor", "neural"], 512),
    }
    if prior:
        for name in ("archived", "retained", "monitor"):
            if data[name] != common.fetch(store, prior["data"][name]):
                raise ValueError("an earlier role or monitored projection changed")
    broad = balanced(included["retained", "neural"] + included["fresh", "neural"], cap)
    shadow_count = len(matched) if len({r["family"] for r in matched}) >= 1024 else 1024
    data.update(broad=broad, shadow=shadow(broad, shadow_count))
    if not data["monitor"] or len({r["family"] for r in broad}) < 1024:
        raise ValueError("insufficient contributing families")
    summary = {name: describe(rows) for name, rows in data.items()}
    # The old scalar set is reconstructed only from earlier train-only observations.
    blocked = held | exposed | protected
    remap = common.fetch(store, res["anchor_clusters"])
    refs = []
    anchor_count = 0
    anchor_families = set()
    for i, ref in enumerate(original["anchors"]):
        rows = []
        for r in common.fetch(prev, ref):
            if r["cluster"] in remap and supply.key(r["inputs"]) not in blocked:
                family = remap[r["cluster"]]
                anchor_families.add(family)
                rows.append(dict(r, cluster=family))
        refs.append(save(f"anchor-{i:02}", rows))
        anchor_count += len(rows)
    if anchor_families.intersection(
        r["family"] for rows in data.values() for r in rows
    ):
        raise ValueError("anchor cluster overlaps an experimental family")
    mappings = {name: save(name, rows) for name, rows in data.items()}
    reserved = [
        o
        for bank in ("monitor", "panel", "development", "attribution", "spares")
        for o in common.fetch(store, res["banks"][bank])
    ]
    if (
        len(games) != len(new)
        or new != common.fetch(store, res["banks"]["fresh"])[: len(new)]
    ):
        raise ValueError("fresh training games differ from the registered prefix")
    dataset = original_data.publish_self_play(
        assets.cloud(network.GAME, network.PROFILE),
        work,
        [],
        new,
        games,
        reserved,
        dict(
            archive=campaign.APPROVED["dataset"],
            projection="forced-child-pointwise",
            monitor_role="reserved",
            registration=cfg["reservation"],
            audit=cfg["audit"],
            data=mappings,
            mover=common.MODEL,
            seed=campaign.SEED,
            approval=campaign.APPROVAL,
        ),
        source=campaign.STORE,
    )
    return common.save(
        store,
        prefix + "/corpus.json",
        dict(
            approval=campaign.APPROVAL,
            reservation=cfg["reservation"],
            audit=cfg["audit"],
            datasets=[campaign.APPROVED["dataset"], dataset],
            size=cap,
            counts=summary,
            collisions=dict(collisions),
            anchors=refs,
            anchor_rows=anchor_count,
            anchor_families=len(anchor_families),
            data=mappings,
            monitor_keys=save("monitor-keys", sorted(held)),
            reliability=save(
                "reliability", {k: quality.summary(v) for k, v in observations.items()}
            ),
        ),
    )
