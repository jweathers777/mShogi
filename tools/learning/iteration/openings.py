"""Freeze development, structural test and formal banks before fitting a candidate."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, generate, network
from tools.learning.bootstrap import catalog, convergence, fresh_openings, pv_data as pv
from . import common

BANK_B = "2a0b03d7ca33de4143833c7912a82b775c5ba74f5ba7c8e8a1afde609122a088"
QUOTAS = {
    "width": 48,
    "attribution": 48,
    "development": 192,
    "panel": 128,
    "test": 128,
    "spares": 32,
}


def read_old(store, key, sha=None):
    raw = store.get(key)
    if sha is not None and digest(raw) != sha:
        raise ValueError(f"wrong historical input {key}")
    return decode(gzip.decompress(raw) if key.endswith(".gz") else raw)


def trajectory_keys(opening, moves, plies):
    import mshogi_learning as native

    (arrays,) = native.encode_trajectories([(opening, moves, plies)])
    return [generate.input_key(a).hex() for a in arrays]


def prior_evidence(store):
    old = read_old(store, "openings-extension.json.gz", pv.ORIGINAL)
    a = read_old(store, "convergence-v1/fresh-openings-v2.json.gz", pv.BANK_A)
    b = read_old(store, pv.PREFIX + "/bank-b.json.gz", BANK_B)
    res = read_old(store, pv.PREFIX + "/reservation.json")
    corpus = read_old(store, pv.PREFIX + "/corpus.json")
    selection = read_old(store, pv.PREFIX + "/selection.json")
    panel = common.fetch(store, res["panel"])
    new_aliases = gzip.decompress(pv.fetch(store, corpus["new_aliases"]))
    prior = {new_aliases[i : i + 32].hex() for i in range(0, len(new_aliases), 32)}
    prior.update(pv.prior_successors(store))
    panel_by_family = {r["family"]: r for r in panel}
    judged = common.fetch(store, selection["judgments"])
    if len(judged) != 512 or {r["family"] for r in judged} != set(panel_by_family):
        raise ValueError("prior move panel and judged families differ")
    for r in judged:
        history = panel_by_family[r["family"]]["moves"]
        children = ({"moves": history + [move]} for move in r.get("judgments", {}))
        prior.update(catalog.identities(children))
    roots = [r for key in ("exposed", "performance", "development") for r in old[key]]
    roots += (
        a["development"]
        + b["development"]
        + read_old(store, "convergence-v1/move-panel.json")
        + panel
        + catalog.tactical_roots()
    )
    for op in roots:
        if op.get("family", "").startswith("tactic-"):
            op.pop("family")
    result = read_old(store, "pointwise-formal-v1/qualification-outcome.json")
    if (result["untouched_suffix_first"], result["untouched_suffix_count"]) != (
        502,
        3098,
    ):
        raise ValueError("formal exposure changed")
    observed = set()
    for key in ["ordered", "overshoot"]:
        ref = dict(result[key])
        ref["key"] = "pointwise-formal-v1/" + ref["key"]
        reports = common.fetch(store, ref)
        for game in reports["games"]:
            op = old["qualification"][game["index"]]
            moves = game["moves"]
            if moves[: len(op["moves"])] != op["moves"]:
                raise ValueError("archived match history differs from opening")
            prior.update(
                trajectory_keys(
                    {"moves": op["moves"]},
                    moves[len(op["moves"]) :],
                    list(range(len(moves) - len(op["moves"]) + 1)),
                )
            )
            observed.add(game["index"])
    if len(observed) != 488 or max(observed) != 501:
        raise ValueError("formal/overshoot archives incomplete")
    return old, roots, prior, res, panel


def sample_aliases(store, old):
    """Use actual retained and discarded bootstrap inputs; never request a test-label shard."""
    import mshogi_learning as native

    original = {r["id"]: r for r in old["starts"]}
    remote = assets.cloud(network.GAME, network.PROFILE)
    keys = set()
    count = 0
    for identity, manifest in pv.lineage(remote).items():
        games = pv.verified_rows(remote, manifest, identity, "games")
        for batch in generate.batches(games, 64):
            data = [
                (
                    {"moves": original[g["opening_id"]]["moves"]},
                    g["moves"],
                    g["selected_plies"],
                )
                for g in batch
            ]
            for observations in native.encode_trajectories(data):
                count += len(observations)
                keys.update(generate.input_key(x).hex() for x in observations)
    if count != 1065719:
        raise ValueError(f"original observation coverage changed: {count}")
    return keys


def choose_cohort(starts, forbidden, panel_families):
    # The earlier diagnostic families came from the exposed validation partition.
    # Their role can stay validation; no old diagnostic or test family may train.
    groups = defaultdict(dict)
    for i, op in enumerate(starts[16384:], 16384):
        family = op["original_family"]
        part = generate.partition(family)
        if (
            part == "test"
            or op["family"] in forbidden
            or (
                part == "train"
                and (pv.data_role(family) != pv.TRAIN or op["family"] in panel_families)
            )
        ):
            continue
        source = op["id"].split("-")[0]
        key = (part, source)
        row = dict(
            index=i,
            id=op["id"],
            family=family,
            cluster=op["family"],
            moves=op["moves"],
            source=source,
            role=part,
            previous_diagnostic=op["family"] in panel_families,
        )
        current = groups[key].get(op["family"])
        if current is None or common.rank("trajectory", row["id"]) < common.rank(
            "trajectory", current["id"]
        ):
            groups[key][op["family"]] = row
    result = []
    for part, size in [("train", 896), ("validation", 128)]:
        for source in ["book", "legal"]:
            rows = sorted(
                groups[part, source].values(),
                key=lambda r: common.rank("cohort", r["cluster"]),
            )
            if len(rows) < size:
                raise ValueError(f"insufficient {part}/{source} families: {len(rows)}")
            result.extend(rows[:size])
    # Balance the 128-family supplier prefix in role and source.
    cohorts = {
        k: iter(
            sorted(
                (r for r in result if (r["role"], r["source"]) == k),
                key=lambda r: common.rank("prefix", r["cluster"]),
            )
        )
        for k in groups
        if k[0] in ("train", "validation")
    }
    ordered = []
    for i in range(1024):
        role = "validation" if i % 8 == 7 else "train"
        ordered.extend(next(cohorts[role, s]) for s in ["book", "legal"])
    if len({r["cluster"] for r in ordered}) != 2048:
        raise ValueError("training and validation share clusters")
    return ordered


def reserve(store, cfg, work):
    approval = common.fetch(store, {"key": "campaign.json", "sha256": common.APPROVAL})
    old_store = common.original()
    old, past, exposed, res, diagnostic = prior_evidence(old_store)
    observed = read_old(old_store, "pointwise-formal-v1/qualification-outcome.json")
    cutoff = observed["untouched_suffix_first"]
    original_roles = {r["id"]: r["family"] for r in old["starts"]}
    samples = (
        set() if cfg["operation"] == "anchor-map" else sample_aliases(old_store, old)
    )
    excluded_keys = exposed | samples
    archive = common.fetch(
        store,
        {
            "key": approval["human"]["source_key"],
            "sha256": approval["human"]["source_sha256"],
        },
    )
    human = [
        dict(id=f"human-2013-02-{i}", moves=m) for i, m in enumerate(archive["moves"])
    ]
    seed = approval["legal_seed_first"]
    with ThreadPoolExecutor(4) as pool:
        legal = [
            dict(id=f"legal-{seed + i}", moves=m)
            for i, m in enumerate(
                pool.map(
                    catalog.random_start,
                    ((seed + i, 16) for i in range(cfg["legal_candidates"])),
                )
            )
            if m
        ]
    prior = past + old["starts"] + old["qualification"]
    candidates = sorted(human + legal, key=lambda r: common.rank("candidate", r["id"]))
    catalog.annotate(prior)
    catalog.annotate(candidates)
    fresh_openings.families(prior, candidates)
    for op in old["starts"]:
        op["original_family"] = original_roles[op["id"]]
    # Quarantine any previously assigned cluster that now joins conflicting roles.
    assignment = defaultdict(set)
    for op in old["starts"]:
        assignment[op["family"]].add(generate.partition(op["original_family"]))
    for op in past + old["qualification"][:cutoff]:
        assignment[op["family"]].add("exposed")
    for op in old["qualification"][cutoff:]:
        assignment[op["family"]].add("formal")
    prior_families = set(assignment)
    # Previous PV diagnostic families are exposed validation, usable again only for monitoring.
    diag_ids = {id(r) for r in diagnostic}
    reserved_past = {r["family"] for r in past if id(r) not in diag_ids}
    blocked_cohort = reserved_past | {r["family"] for r in old["qualification"]}
    for op in old["starts"]:
        roles = assignment[op["family"]] - {"exposed"}
        if len(roles) != 1:
            blocked_cohort.add(op["family"])
    cohort = choose_cohort(
        old["starts"], blocked_cohort, {r["family"] for r in diagnostic}
    )
    if cfg["operation"] == "anchor-map":
        saved = common.fetch(store, cfg["reservation"])
        if cohort != common.fetch(store, saved["cohort"]):
            raise ValueError("could not reproduce the frozen cohort")
        study = {r["cluster"] for r in cohort}
        safe = {
            r["original_family"]: r["family"]
            for r in old["starts"]
            if assignment[r["family"]] == {"train"}
            and r["family"] not in study
            and pv.data_role(r["original_family"]) == pv.TRAIN
        }
        return common.save(store, "supply/anchor-families.json.gz", safe)
    short = {r["root"] for r in prior if 0 < len(r.get("moves", [])) < 8}
    conflicts = Counter()
    used = set()
    selected = defaultdict(list)

    def conflicts_at_short(row):
        return any(
            x in short
            for x in catalog.identities(
                {"moves": row["moves"][:n]} for n in range(1, 8)
            )
        )

    for op in old["qualification"][cutoff:]:
        src = op["id"].split("-")[0]
        if (
            assignment[op["family"]] != {"formal"}
            or op["family"] in used
            or op["root"] in excluded_keys
            or op["prefix"] in excluded_keys
            or conflicts_at_short(op)
        ):
            conflicts["old-formal-" + src] += 1
            continue
        selected["formal-" + src].append(catalog.clean(op))
        used.add(op["family"])
    if len(selected["formal-book"]) < 800:
        raise ValueError(f"original-book shortfall {len(selected['formal-book'])}")
    fresh = defaultdict(list)
    targets = {
        "human": 832 + sum(QUOTAS.values()),
        "legal": max(0, 1632 - len(selected["formal-legal"])) + sum(QUOTAS.values()),
    }
    for op in candidates:
        src = op["id"].split("-")[0]
        if len(fresh[src]) >= targets[src] or (
            op["family"] in used or op["family"] in prior_families
        ):
            continue
        if (
            op["root"] in excluded_keys
            or op["prefix"] in excluded_keys
            or conflicts_at_short(op)
        ):
            continue
        if (score := catalog.screen(op)) is None:
            continue
        fresh[src].append(catalog.clean(dict(op, screen_score=score)))
        used.add(op["family"])
        if all(len(fresh[k]) == n for k, n in targets.items()):
            break
    if any(len(fresh[k]) != n for k, n in targets.items()):
        raise ValueError(
            f"extend blind source pool: achieved {[(k, len(fresh[k]), n) for k, n in targets.items()]}"
        )
    banks = {}
    for role, quota in QUOTAS.items():
        both = []
        for a, b in zip(fresh["human"][:quota], fresh["legal"][:quota], strict=True):
            both.extend((a, b))
        for src in fresh:
            del fresh[src][:quota]
        banks[role] = both
    old_legal = len(selected["formal-legal"])
    legal_pool = selected["formal-legal"] + fresh["legal"]
    formal = []
    for i in range(800):
        formal.extend(
            (
                selected["formal-book"][i],
                legal_pool[2 * i],
                fresh["human"][i],
                legal_pool[2 * i + 1],
            )
        )
    banks["qualification"] = formal
    banks["formal-spares"] = (
        selected["formal-book"][800:832]
        + legal_pool[1600:1632]
        + fresh["human"][800:832]
    )
    all_families = [r["family"] for v in banks.values() for r in v]
    if len(set(all_families)) != len(all_families):
        raise ValueError("registered banks overlap")
    cohort_ref = common.save(store, "cohort.json.gz", cohort)
    refs = {
        role: common.save(store, f"banks/{role}.json.gz", v)
        for role, v in banks.items()
    }
    # Holdouts and existing scored descendants stay out of subsequent corpus construction.
    block_keys = set(exposed)
    for op in past + old["qualification"]:
        block_keys.update((op["root"], op["prefix"]))
    bank_families = set(all_families)
    for op in candidates:
        if op["family"] in bank_families:
            block_keys.update((op["root"], op["prefix"]))
    key_ref = common.save(store, "protected-inputs.json.gz", sorted(block_keys))
    return common.save(
        store,
        "reservation.json",
        dict(
            approval=common.APPROVAL,
            banks=refs,
            cohort=cohort_ref,
            protected=key_ref,
            sizes={k: len(v) for k, v in banks.items()},
            original_sample_inputs=len(samples),
            formal_exclusions=dict(conflicts),
            old_seeded_used=min(1600, old_legal),
            old_formal_suffix=[502, 3600],
            cohort_diagnostic_validation=sum(r["previous_diagnostic"] for r in cohort),
            image=cfg["image"],
        ),
    )
