"""Join the archived study cohort to original labels and collect F1 targets and outcomes."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import math
from statistics import mean, stdev
import time

from tools.experiments.core import decode, digest
from tools.learning import assets, generate, network, trainer
from tools.learning.bootstrap import convergence, generation, pv_data
from . import common

SHARD = 16
SHALLOW, DEEP, AUDIT = 131072, 524288, 1048576


def sample(rows, family):
    """Choose one observation per temporal quantile, reproducible before new scores exist."""
    ordered = sorted(rows, key=lambda x: x["ply"])
    n = min(len(ordered), 16)
    return [
        min(
            ordered[i * len(ordered) // n : (i + 1) * len(ordered) // n],
            key=lambda r: common.rank("sample", family, r["ply"]),
        )
        for i in range(n)
    ]


def candidate_key(prefix, index):
    return f"supply/{prefix}/{index:04}.json.gz"


def prepare(store, cfg, work):
    res = common.fetch(store, cfg["reservation"])
    cohort = common.fetch(store, res["cohort"])
    wanted = {r["id"]: r for r in cohort}
    remote = assets.cloud(network.GAME, network.PROFILE)
    source = convergence.DATASET
    manifest = assets.checked_manifest(remote.get(source + "/manifest.json"), source)
    samples = defaultdict(list)
    for role in ("train", "validation"):
        for row in pv_data.verified_rows(remote, manifest, source, role):
            name = row["game_id"]
            if name in wanted:
                if (role, row["family"]) != (
                    wanted[name]["role"],
                    wanted[name]["family"],
                ):
                    raise ValueError("archive source/role mismatch")
                samples[name].append(row)
    games = {}
    for g in pv_data.verified_rows(remote, manifest, source, "games"):
        name = g["opening_id"]
        if name not in wanted:
            continue
        if g["family"] != wanted[name]["family"] or g["first_score_twice"] is None:
            raise ValueError("ineligible or unfinished archived trajectory")
        rows = sample(samples[name], wanted[name]["cluster"])
        if any(
            r["ply"] not in g["selected_plies"]
            or r["teacher_nodes"] > SHALLOW
            or r["play_nodes"] > 16384
            for r in rows
        ):
            raise ValueError("archived limits or eligible histories differ")
        games[name] = dict(opening=wanted[name], game=g, samples=rows, dataset=source)
    if set(games) != set(wanted):
        raise ValueError("incomplete matched archive")
    refs = []
    for first in range(0, len(cohort), SHARD):
        rows = [games[op["id"]] for op in cohort[first : first + SHARD]]
        refs.append(common.save(store, candidate_key("original", first), rows))
    return common.save(
        store,
        "supply/original.json",
        dict(
            shards=refs,
            family_count=len(games),
            rows=sum(len(v["samples"]) for v in games.values()),
            dataset=source,
            reservation=cfg["reservation"],
        ),
    )


def finite(j):
    return (
        j["kind"] == "move"
        and j["depth"] > 0
        and not j["mate"]
        and j["score"] is not None
    )


def label(observation, root, model, tiers):
    import mshogi_learning as native

    jobs = [(root, depth, nodes) for _, depth, nodes in tiers]
    values = native.judge_roots(jobs, model, common.MODEL)
    labels = {}
    for (name, depth, nodes), j in zip(tiers, values, strict=True):
        if j.pop("inputs") != observation["inputs"] or j["evaluator"] != common.MODEL:
            raise ValueError(
                "teacher position/evaluator differs from the original history"
            )
        labels[name] = j
    if "audit" in labels:
        (j,) = native.judge_classical_roots([(root, 16, SHALLOW)])
        if j.pop("inputs") != observation["inputs"]:
            raise ValueError("classical audit root differs")
        labels["classical16"] = j
    return dict(
        observation, labels=labels, key=generate.input_key(observation["inputs"]).hex()
    )


def play(row, model, tier, sealed=False):
    import mshogi_learning as native

    op = row["opening"]
    seed = int(common.rank("play", op["id"])[:16], 16)
    settings = generation.settings(True, tier)
    if not sealed:
        # Use exactly the original two-ply interval offsets on the common opening.
        seed = row["game"]["seed"]
    (game,) = native.learned_games(
        [{"moves": op["moves"]}], [seed], settings, model, common.MODEL
    )
    if game["play_evaluator"] != common.MODEL:
        raise ValueError("F1 did not play this full trajectory")
    samples = sample(game.pop("samples"), op["cluster"])
    game.update(seed=seed, settings=settings)
    return dict(opening=op, samples=samples, game=game)


def old_or_new(row, cohort_index, mode, model, tier):
    op, game, samples = row["opening"], row["game"], row["samples"]
    output = []
    # One independent audit ply per full set of sixteen; rotate its location across games.
    start = int(common.rank("audit-offset", op["cluster"])[:16], 16) % 16
    for i, r in enumerate(samples):
        root = {"moves": op["moves"] + game["moves"][: r["ply"]]}
        tiers = (
            [("shallow", 24, SHALLOW), ("deep", 24, DEEP)]
            if mode == "old"
            else [("selected", 24, tier)]
        )
        if mode == "old" and i == start:
            tiers += [("audit", 24, AUDIT), ("learned16", 16, SHALLOW)]
        output.append(label(r, root, model, tiers))
    return dict(opening=op, index=cohort_index, game=game, samples=output)


def attached_teacher(tier):
    return dict(
        generation=common.F1,
        evaluator=common.MODEL,
        nodes=tier,
        depth=24,
        table_mb=4,
        score="last-complete-iteration",
        work="bounded search plus fresh completed-depth replay",
    )


def joined_game(observation, tier):
    """Describe the labels actually attached after play, including in an archived pilot game."""
    raw = observation["game"]
    mover = {
        k: raw["settings"][k]
        for k in ("play_nodes", "play_depth", "max_plies", "table_mb")
    }
    scores = [(s["ply"], s["labels"]["selected"]) for s in observation["samples"]]
    return dict(
        raw,
        mover_settings=mover,
        settings=dict(mover, teacher_nodes=tier, teacher_depth=24),
        teacher=attached_teacher(tier),
        selected_plies=[i for i, j in scores],
        teacher_work=[
            [i, j["depth"], j["nodes"] + j["replay_nodes"]] for i, j in scores
        ],
        teacher_bounded_work=[[i, j["nodes"]] for i, j in scores],
        teacher_replay_work=[[i, j["replay_nodes"]] for i, j in scores],
    )


def collect(store, cfg, work, index):
    mode = cfg["population"]
    res = common.fetch(store, cfg["reservation"])
    tier = SHALLOW
    if mode in ("self", "sealed"):
        choice = common.fetch(store, cfg["choice"])
        if (
            cfg["choice"]["key"] != "supply/choice.json"
            or choice["prefix"] is not False
            or choice["original"] != cfg["original"]
            or choice["tier"]
            not in (
                SHALLOW,
                DEEP,
            )
        ):
            raise ValueError("wrong teacher choice")
        tier = choice["tier"]
    elif mode not in ("old", "play"):
        raise ValueError("unknown supplier")
    manifest = common.fetch(store, cfg["original"])
    if manifest["reservation"] != cfg["reservation"]:
        raise ValueError("incorrect cohort")
    limit = 256 if mode == "sealed" else 2048
    first, end = cfg["first"], cfg["end"]
    if not (first % SHARD == end % SHARD == 0 and 0 <= first < end <= limit):
        raise ValueError("invalid cohort range")
    model = common.model_bytes(work)
    if mode == "sealed":
        ops = common.fetch(store, res["banks"]["test"])
    refs = []
    for offset in range(first + index * SHARD, end, cfg["tasks"] * SHARD):
        key = candidate_key(mode, offset)
        if mode == "sealed":
            rows = [
                dict(
                    opening=dict(
                        op,
                        cluster=op["family"],
                        role="test",
                        source=op["id"].split("-")[0],
                    )
                )
                for op in ops[offset : offset + SHARD]
            ]
        else:
            rows = common.fetch(store, manifest["shards"][offset // SHARD])
        source = dict(
            reservation=cfg["reservation"],
            source=cfg["original"],
            parent=common.F1,
            model=common.MODEL,
            tier=tier if mode != "old" else [SHALLOW, DEEP, AUDIT],
            mode=mode,
            index=offset,
            image=cfg["image"],
        )
        if mode == "play" and (first, end) != (0, 128):
            raise ValueError("unapproved pilot range")
        if store.exists(key):
            raw = store.get(key)
            saved = decode(gzip.decompress(raw))
            if saved["source"] != source:
                raise ValueError("persisted supplier identity mismatch")
            ref = dict(key=key, sha256=digest(raw))
        else:
            begin = time.monotonic()
            with ThreadPoolExecutor(2) as pool:
                if mode == "self" and offset < 128:
                    pilot = decode(
                        gzip.decompress(store.get(candidate_key("play", offset)))
                    )
                    if (pilot["source"]["model"], pilot["source"]["reservation"]) != (
                        common.MODEL,
                        cfg["reservation"],
                    ):
                        raise ValueError("pilot mismatch")
                    rows = pilot["games"]
                elif mode != "old":
                    rows = list(
                        pool.map(
                            lambda row: play(row, model, tier, mode == "sealed"), rows
                        )
                    )
                if mode != "play":
                    tasks = [
                        pool.submit(old_or_new, r, i, mode, model, tier)
                        for i, r in enumerate(rows, offset)
                    ]
                    rows = [t.result() for t in tasks]
            saved = dict(source=source, games=rows, elapsed=time.monotonic() - begin)
            ref = common.save(store, key, saved)
        counts = Counter()
        for g in saved["games"]:
            game = g["game"]
            counts.update(
                games=1,
                plies=len(game["moves"]),
                samples=len(g["samples"]),
                fallback=len(game["fallback_plies"]),
                unfinished=int(game["outcome"] is None),
            )
            if mode != "old":
                counts["play_nodes"] += sum(x[1] for x in game["play_work"])
            for sample_row in g["samples"]:
                for k, judgment in sample_row.get("labels", {}).items():
                    counts[k + "_requests"] += 1
                    counts[k + "_nodes"] += judgment["nodes"] + judgment["replay_nodes"]
                    counts[k + "_finite"] += finite(judgment)
        if mode == "sealed":
            # The consumer only needs structural keys and the immutable target-shard digest.
            common.save(
                store,
                candidate_key("sealed-aliases", offset),
                [
                    dict(
                        family=g["opening"]["cluster"],
                        id=g["opening"]["id"],
                        samples=[
                            dict(ply=s["ply"], key=s["key"]) for s in g["samples"]
                        ],
                    )
                    for g in saved["games"]
                ],
            )
            counts = {k: v for k, v in counts.items() if k in ("games", "samples")}
        common.save(
            store,
            candidate_key(mode + "-work", offset),
            dict(elapsed=saved["elapsed"], counts=counts, ref=ref),
        )
        refs.append(ref)
    return dict(shards=refs)


def probability(cp):
    return 1 / (1 + math.exp(-max(-32000, min(32000, cp)) * trainer.LOG_ODDS_PER_CP))


def estimate(values):
    values = list(values)
    return dict(
        mean=mean(values),
        se=stdev(values) / math.sqrt(len(values)) if len(values) > 1 else 0,
        n=len(values),
    )


def audit(store, cfg, work):
    original = common.fetch(store, cfg["original"])
    from . import corpus
    from tools.learning.bootstrap import pv_labels

    res = common.fetch(store, cfg["reservation"])
    blocked = set(common.fetch(store, res["protected"]))
    children = common.fetch(store, cfg["children"])
    if children["reservation"] != cfg["reservation"]:
        raise ValueError("wrong successor reservation")
    blocked.update(children["keys"])
    old = common.original()
    prev = decode(old.get(pv_data.PREFIX + "/reservation.json"))
    roles = pv_labels.inputs(old, prev["aliases"])
    scores = defaultdict(list)
    costs = Counter()
    for i in range(0, cfg["end"], SHARD):
        report = decode(gzip.decompress(store.get(candidate_key("old-work", i))))
        batch = common.fetch(store, report["ref"])
        if batch["source"]["source"] != cfg["original"]:
            raise ValueError("unrelated cohort in audit")
        costs.update(report["counts"])
        costs["seconds"] += report["elapsed"]
        for game in batch["games"]:
            paired_depth = []
            paired_brier = []
            for row in game["samples"]:
                lab = row["labels"]
                if row["key"] in blocked or not corpus.role_match(
                    game["opening"]["role"],
                    roles.get(bytes.fromhex(row["key"]), 0),
                    True,
                    False,
                ):
                    costs["protected_samples"] += 1
                    costs["audit_protected"] += int("audit" in lab)
                    continue
                if all(finite(lab[k]) for k in ("shallow", "deep")):
                    a, b = [probability(lab[k]["score"]) for k in ("shallow", "deep")]
                    z = row["result_to_move"]
                    paired_brier.append((b - z) ** 2 - (a - z) ** 2)
                    paired_depth.append(lab["deep"]["depth"] - lab["shallow"]["depth"])
                    costs["common_pair_rows"] += 1
                if "audit" not in lab:
                    continue
                if all(finite(lab[k]) for k in ("shallow", "deep", "audit")):
                    z = row["result_to_move"]
                    a, b, c = [
                        probability(lab[k]["score"])
                        for k in ("shallow", "deep", "audit")
                    ]
                    scores["reference_gain"].append((a - c) ** 2 - (b - c) ** 2)
                    scores["brier_cost"].append((b - z) ** 2 - (a - z) ** 2)
                    scores["depth_gain"].append(
                        lab["deep"]["depth"] - lab["shallow"]["depth"]
                    )
                for left, right in (
                    ("learned16", "classical16"),
                    ("shallow", "learned16"),
                ):
                    if finite(lab[left]) and finite(lab[right]):
                        cp, cq = lab[left]["score"], lab[right]["score"]
                        a, b = probability(cp), probability(cq)
                        prefix = left + "_minus_" + right
                        scores[prefix + "_absolute_cp"].append(abs(cp - cq))
                        scores[prefix + "_probability_mse"].append((a - b) ** 2)
                        z = row["result_to_move"]
                        scores[prefix + "_brier"].append((a - z) ** 2 - (b - z) ** 2)
                if finite(lab["learned16"]) and finite(lab["shallow"]):
                    scores["depth16_effect_cp"].append(
                        lab["shallow"]["score"] - lab["learned16"]["score"]
                    )
                if finite(lab["learned16"]) and finite(lab["classical16"]):
                    scores["matched_teacher_delta_cp"].append(
                        lab["learned16"]["score"] - lab["classical16"]["score"]
                    )
                if finite(lab["classical16"]):
                    scores["historical_partial_delta_cp"].append(
                        row["teacher_cp"] - lab["classical16"]["score"]
                    )
                    scores["classical_bounded_archive_delta_cp"].append(
                        row["teacher_cp"] - lab["classical16"]["bounded_score"]
                    )
            if paired_depth:
                scores["all_depth_gain"].append(mean(paired_depth))
                scores["all_brier_cost"].append(mean(paired_brier))
    stats = {k: estimate(v) for k, v in scores.items()}
    gain, brier, depth = [
        stats[k] for k in ("reference_gain", "all_brier_cost", "all_depth_gain")
    ]
    tier = (
        DEEP
        if gain["mean"] > gain["se"]
        and depth["mean"] > 0
        and brier["mean"] <= brier["se"]
        else SHALLOW
    )
    prefix = cfg["end"] == 128
    if cfg["end"] not in (128, original["family_count"]):
        raise ValueError("unexpected audit boundary")
    return common.save(
        store,
        "supply/prefix.json" if prefix else "supply/choice.json",
        dict(
            stats=stats, costs=costs, tier=tier, original=cfg["original"], prefix=prefix
        ),
    )
