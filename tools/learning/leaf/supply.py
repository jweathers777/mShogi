"""Obtain pointwise values at F1's shallow PV leaves on matched and fresh histories."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
from statistics import mean
import time

from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import GCSStore
from tools.learning import generate
from tools.learning.bootstrap import generation, pv_data, pv_labels
from tools.learning.iteration import common, supply as original
from . import campaign, openings

CHUNK = 16
SHALLOW = 16_384
DEEP = 524_288
AUDIT = 1_048_576


def key(inputs):
    return generate.input_key(inputs).hex()


def finite(s):
    return (
        s["kind"] == "move"
        and s["depth"] > 0
        and s["score"] is not None
        and not s["mate"]
        and not s["pv_claim"]
        and not s["pv_claimable"]
        and s["pv_outcome"] is None
    )


def proposals(samples, history):
    """One hashed history per temporal quarter before a second pass in that quarter."""
    rows = sorted(samples, key=lambda x: x["ply"])
    result = []
    for q in range(4):
        options = rows[q * len(rows) // 4 : (q + 1) * len(rows) // 4]
        result.append(
            sorted(options, key=lambda s: campaign.rank("ply", history, s["ply"]))[:2]
        )
    return result


def search(moves, depth, nodes, model, trace=False):
    import mshogi_learning as native

    (result,) = native.project_roots(
        [({"moves": moves}, depth, nodes, trace)], model, common.MODEL
    )
    if (
        result["evaluator"] != common.MODEL
        or result["nodes"] > nodes
        or result["replay_nodes"] > nodes
        or result["depth"] > depth
    ):
        raise ValueError("mismatched F1 model or requested work")
    if result["kind"] == "move" and (
        not result["pv"] or result["pv"][0] != result["action"]
    ):
        # A node limit before the first complete root PV is ineligible.
        if result["depth"]:
            raise ValueError("completed PV action differs")
    result["requested"] = [depth, nodes]
    return result


def path_keys(moves, pv):
    import mshogi_learning as native

    (arrays,) = native.encode_trajectories(
        [({"moves": moves}, pv, list(range(len(pv) + 1)))]
    )
    return [key(x) for x in arrays]


def permitted(k, masks, monitor):
    roles, blocked, old_inputs, _ = masks
    previous = roles.get(bytes.fromhex(k), 0)
    if k in blocked or k in masks[3]:
        return False
    if monitor:
        return not previous and k not in old_inputs
    return previous in (0, pv_data.TRAIN)


def pair(moves, played, sample, quarter, model, masks, monitor):
    root = key(sample["inputs"])
    obs = dict(
        ply=sample["ply"],
        quarter=quarter,
        played=played,
        root=root,
        side=sample["side"],
        outcome=sample["result_to_move"],
        queries=[],
        branches=[],
        keys=[root],
    )

    def reject(reason):
        return dict(obs, reason=reason)

    def ask(line, d, n, trace=False):
        result = search(line, d, n, model, trace)
        obs["queries"].append([d, n, result["nodes"], result["replay_nodes"]])
        return result

    if not permitted(root, masks, monitor):
        return reject("root_alias")
    a = ask(moves, 10, SHALLOW)
    b = ask(moves, 24, 131072)
    obs["proposers"] = [a, b]
    if any(not finite(v) for v in (a, b)):
        return reject("nonfinite_proposal")
    if any(key(v["inputs"]) != root for v in (a, b)):
        raise ValueError("temporal sample does not replay")
    legal = a.pop("legal")
    if set(b.pop("legal")) != set(legal):
        raise ValueError("legal action set changed")
    first, second = a["action"], b["action"]
    obs["agreement"] = first == second
    if first == second:
        if int(campaign.rank("agreement", moves)[:8], 16) % 4:
            return reject("agreement_unsampled")
        alternatives = sorted(
            (m for m in legal if m != first),
            key=lambda m: campaign.rank("alternate", moves, m),
        )[:2]
        if not alternatives:
            return reject("forced")
        second = alternatives[0]
        if len(alternatives) == 2:
            alt = [(m, ask(moves + [m], 12, 4096)) for m in alternatives]
            obs["alternates"] = alt
            for _, v in alt:
                v.pop("legal", None)
            valid = [(m, v) for m, v in alt if finite(v)]
            if not valid:
                return reject("no_finite_alternative")
            second = min(valid, key=lambda t: t[1]["score"])[0]
    if first == second or first not in legal or second not in legal:
        raise ValueError("invalid forced actions")
    for m in (first, second):
        child = moves + [m]
        shallow = ask(child, 12, SHALLOW, True)
        branch = dict(move=m, shallow=shallow)
        obs["branches"].append(branch)
        if not finite(shallow) or shallow["tip"]["reason"] is not None:
            return reject(
                "nonfinite_shallow" if not finite(shallow) else shallow["tip"]["reason"]
            )
        tip = shallow["tip"]
        sign = (-1) ** (1 + len(shallow["pv"]))
        keys = path_keys(child, shallow["pv"])
        if (
            keys[0] != key(shallow["inputs"])
            or keys[-1] != key(tip["inputs"])
            or tip["sign"] != sign
            or shallow["score"] != -sign * tip["native_cp"]
        ):
            raise ValueError("native PV projection does not replay")
        obs["keys"].extend(keys)
        if any(not permitted(x, masks, monitor) for x in keys):
            return reject("shallow_path_alias")
    if key(obs["branches"][0]["shallow"]["tip"]["inputs"]) == key(
        obs["branches"][1]["shallow"]["tip"]["inputs"]
    ):
        return reject("identical_tip")
    for branch in obs["branches"]:
        child = moves + [branch["move"]]
        judge = ask(child, 24, DEEP)
        judge.pop("legal", None)
        branch["judge"] = judge
        if not finite(judge):
            return reject("nonfinite_deep")
        if judge["inputs"] != branch["shallow"]["inputs"]:
            raise ValueError("different forced child")
        keys = path_keys(child, judge["pv"])
        obs["keys"].extend(keys)
        if any(not permitted(x, masks, monitor) for x in keys):
            return reject("deep_path_alias")
    if int(campaign.rank("repeat", moves)[:8], 16) % 16 == 0:
        for branch in obs["branches"]:
            j = ask(moves + [branch["move"]], 24, AUDIT)
            j.pop("legal", None)
            branch["repeat"] = j
    return dict(obs, reason="admitted")


def new_game(op, model):
    import mshogi_learning as native

    seed = int(campaign.rank("mover", op["id"])[:16], 16)
    settings = generation.settings(True, DEEP)
    settings["teacher_depth"] = 24
    (game,) = native.learned_games(
        [{"moves": op["moves"]}], [seed], settings, model, common.MODEL
    )
    if game["play_evaluator"] != common.MODEL:
        raise ValueError("wrong self-play evaluator")
    samples = game.pop("samples")
    game.update(
        seed=seed, settings=settings, selected_plies=[s["ply"] for s in samples]
    )
    return dict(opening=op, game=game, samples=samples)


def work_item(op, bank, sources, model, masks, pilot, breadth_only=False):
    cohort = {}
    monitor = bank == "monitor"
    sequence = sorted(
        range(4), key=lambda q: campaign.rank("quarter", op["cluster"], q)
    )
    for name, example in sources.items():
        game = example["game"]
        if name == "neural" and game["play_evaluator"] != common.MODEL:
            raise ValueError("wrong archived mover")
        if (
            (game["moves"] and len(game["moves"]) > 500)
            or example["opening"]["id"] != op["id"]
            or example["opening"]["moves"] != op["moves"]
        ):
            raise ValueError("trajectory is not on the reserved start")
        path = path_keys(op["moves"], game["moves"])
        first_block = next(
            (
                i
                for i, k in enumerate(path)
                if k in masks[3] and not (monitor and i == 0)
            ),
            len(path),
        )
        cohort[name] = dict(game=game, path=path, attempts=[], first_block=first_block)
    candidates = {
        s: proposals(example["samples"], op["cluster"])
        for s, example in sources.items()
    }
    success = {s: set() for s in sources}
    wanted = (
        2 if monitor or int(campaign.rank("two", op["cluster"])[:8], 16) % 2 == 0 else 1
    )
    if breadth_only:
        if pilot or bank != "fresh":
            raise ValueError("one-pair stopping only applies to fresh expansion")
        wanted = 1
    # One full first pass in the pilot estimates the yield within four quarters.
    for turn in range(2 if bank == "retained" else 1):
        for q in sequence:
            if (turn or not pilot) and len(
                set.intersection(*success.values())
            ) >= wanted:
                break
            for s, rows in cohort.items():
                opts = candidates[s][q]
                if q in success[s] or len(opts) <= turn:
                    continue
                if turn and not any(q in found for found in success.values()):
                    continue
                row = opts[turn]
                ply = row["ply"]
                if ply >= rows["first_block"]:
                    continue
                if rows["path"][ply] != key(row["inputs"]):
                    raise ValueError("sample input changed")
                moves = rows["game"]["moves"]
                obs = pair(
                    op["moves"] + moves[:ply], moves[ply], row, q, model, masks, monitor
                )
                rows["attempts"].append(obs)
                if obs["reason"] == "admitted":
                    success[s].add(q)
    return dict(opening=op, sources=cohort)


def slices(res, blocks):
    for name, first, end in blocks:
        if (
            name not in ("fresh", "retained", "monitor")
            or not 0 <= first < end <= res["sizes"][name]
            or first % CHUNK
            or (end % CHUNK and end != res["sizes"][name])
        ):
            raise ValueError("range outside frozen opening cohort")
        for i in range(first, end, CHUNK):
            yield name, i, min(end, i + CHUNK)


def raw_name(bank, first):
    return f"leaves/{bank}/{first:05}.json.gz"


def inherited(res, needed):
    if not needed:
        return {}
    prev = GCSStore(common.STORE)
    prior = common.fetch(prev, res["previous"])
    original_rows = common.fetch(prev, prior["cohort"])
    refs = common.fetch(prev, res["old_corpus"])["suppliers"]
    lookup = {r["key"]: r for r in refs}
    starts = {i // 16 * 16 for i, o in enumerate(original_rows) if o["id"] in needed}

    def read(key):
        ref = lookup[key]
        data = common.fetch(prev, ref)
        side = "neural" if data["source"]["mode"] == "self" else "archived"
        rows = data["games"]
        first = data["source"]["index"]
        if [r["opening"] for r in rows] != original_rows[first : first + 16] or data[
            "source"
        ]["model"] != common.MODEL:
            raise ValueError("inherited shard no longer matches the original games")
        return side, [r for r in rows if r["opening"]["id"] in needed]

    result = defaultdict(dict)
    with ThreadPoolExecutor(6) as workers:
        for side, rows in workers.map(
            read,
            [
                original.candidate_key(k, i)
                for i in sorted(starts)
                for k in ("old", "self")
            ],
        ):
            for row in rows:
                result[row["opening"]["id"]][side] = row
    if set(result) != needed or any(
        set(s) != {"neural", "archived"} for s in result.values()
    ):
        raise ValueError("incomplete inherited neural and archive data")
    return result


def collect(store, cfg, work, slot):
    res = common.fetch(store, cfg["reservation"])
    if res["approval"] != campaign.APPROVAL:
        raise ValueError("reservation must precede self play")
    inventory = list(slices(res, cfg["blocks"]))[slot :: cfg["tasks"]]
    banks = {
        name: common.fetch(store, res["banks"][name])
        for name in {g[0] for g in inventory}
    }
    needed = {
        o["id"]
        for name, i, e in inventory
        if name == "retained"
        for o in banks[name][i:e]
    }
    prior = inherited(res, needed)
    model = common.model_bytes(work)
    masks = (
        pv_labels.inputs(common.original(), res["historical"]),
        set(common.fetch(store, res["protected"])),
        set(common.fetch(store, res["past_study"])),
        set(common.fetch(store, res["protected_roots"])),
    )
    results = []
    with ThreadPoolExecutor(2) as executor:
        for name, i, end in inventory:
            file = raw_name(name, i)
            ops = banks[name][i:end]
            identity = dict(
                reservation=cfg["reservation"],
                bank=name,
                first=i,
                end=end,
                model=common.MODEL,
                opening_hash=digest(encode(ops)),
                seed=campaign.SEED,
                image=cfg["image"],
                pilot=cfg.get("pilot", False),
                breadth_only=cfg.get("breadth_only", False),
            )
            if store.exists(file):
                cached = store.get(file)
                if decode(gzip.decompress(cached))["source"] != identity:
                    raise ValueError(
                        "different collection identity at committed offset"
                    )
                results.append(dict(key=file, sha256=digest(cached)))
                continue

            t = time.monotonic()
            games = {}
            if name != "retained":
                mover_file = f"movers/{name}/{i:05}.json.gz"
                if store.exists(mover_file):
                    receipt = openings.get(store, mover_file)
                    if receipt["source"] != identity:
                        raise ValueError(
                            "mover shard identity differs from planned source"
                        )
                else:
                    movers = list(executor.map(lambda o: new_game(o, model), ops))
                    receipt = dict(
                        source=identity, games=movers, seconds=time.monotonic() - t
                    )
                    common.save(store, mover_file, receipt)
                if [g["opening"] for g in receipt["games"]] != ops:
                    raise ValueError("incomplete or reordered mover shard")
                games = {row["opening"]["id"]: row for row in receipt["games"]}

            def run(op):
                sources = (
                    prior[op["id"]]
                    if name == "retained"
                    else dict(neural=games[op["id"]])
                )
                return work_item(
                    op,
                    name,
                    sources,
                    model,
                    masks,
                    identity["pilot"],
                    identity["breadth_only"],
                )

            rows = list(executor.map(run, ops))
            results.append(
                common.save(
                    store,
                    file,
                    dict(source=identity, rows=rows, seconds=time.monotonic() - t),
                )
            )
    return dict(shards=results)


def check_shard(store, res, cfg, banks, part):
    name, i, end = part
    file = raw_name(name, i)
    raw = store.get(file)
    data = decode(gzip.decompress(raw))
    ops = banks[name][i:end]
    source = data["source"]
    if (
        [o["opening"] for o in data["rows"]] != ops
        or source["model"] != common.MODEL
        or source["reservation"] != cfg["reservation"]
        or source["opening_hash"] != digest(encode(ops))
        or (source["bank"], source["first"], source["end"]) != (name, i, end)
    ):
        raise ValueError("ordered shard, openings or model changed")
    return dict(key=file, sha256=digest(raw)), data


def reference(pair):
    branches = pair["branches"]
    if "repeat" not in branches[0]:
        return None
    if not all(finite(b["repeat"]) for b in branches):
        return {}

    def probs(field):
        return [
            original.probability(
                -b[field]["score"]
                if field == "shallow"
                else max(-800, min(800, -b[field]["score"]))
            )
            for b in branches
        ]

    shallow, deep, repeat = map(probs, ("shallow", "judge", "repeat"))
    gap = lambda field: branches[1][field]["score"] - branches[0][field]["score"]
    delta = [d - r for d, r in zip(deep, repeat)]
    return dict(
        gap=gap("judge"),
        repeat_gap=gap("repeat"),
        agreement=int(gap("judge") * gap("repeat") > 0),
        bias=mean(delta),
        absolute=mean(abs(x) for x in delta),
        improvement=mean(
            (s - r) ** 2 - (d - r) ** 2 for s, d, r in zip(shallow, deep, repeat)
        ),
    )


def audit(store, cfg, work, slot):
    if slot or cfg["tasks"] != 1:
        raise ValueError("one ordered supply audit required")
    res = common.fetch(store, cfg["reservation"])
    banks = {
        name: common.fetch(store, res["banks"][name]) for name, _, _ in cfg["blocks"]
    }
    metrics = defaultdict(Counter)
    refs = []
    samples = []
    seconds = 0
    held_roots = set(common.fetch(store, res["protected_roots"]))
    attempts = 0
    masks = defaultdict(set)

    def load(part):
        return check_shard(store, res, cfg, banks, part)

    segments = list(slices(res, cfg["blocks"]))
    if len(set(segments)) != len(segments):
        raise ValueError("duplicated supplier range")
    with ThreadPoolExecutor(4) as executor:
        for ref, data in executor.map(load, segments):
            refs.append(ref)
            seconds += data["seconds"]
            for row in data["rows"]:
                op = row["opening"]
                name = data["source"]["bank"]
                common_quarters = []
                for side, group in row["sources"].items():
                    m = metrics[name + "/" + side + "/" + op["source"]]
                    game = group["game"]
                    m.update(
                        games=1,
                        plies=len(game["moves"]),
                        unfinished=int(game["first_score_twice"] is None),
                        fallback=len(game["fallback_plies"]),
                    )
                    if name != "retained":
                        m["mover_nodes"] += sum(x[1] for x in game["play_work"])
                    accepted = set()
                    for obs in group["attempts"]:
                        m["attempts"] += 1
                        attempts += 1
                        m["bounded"] += sum(z[2] for z in obs["queries"])
                        m["replay"] += sum(z[3] for z in obs["queries"])
                        m[obs["reason"]] += 1
                        if "agreement" in obs:
                            m["agreed" if obs["agreement"] else "disagreed"] += 1
                        if obs["reason"] != "admitted":
                            continue
                        accepted.add(obs["quarter"])
                        for k in obs["keys"]:
                            masks[k].add(op["cluster"])
                        samples.append(
                            (
                                op["cluster"],
                                name,
                                side,
                                op["source"],
                                obs["root"],
                                reference(obs),
                                obs["keys"],
                            )
                        )
                    common_quarters.append(accepted)
                    m["families"] += bool(accepted)
                if name == "retained":
                    shared = set.intersection(*common_quarters)
                    metrics["matched/" + op["source"]].update(
                        families=int(bool(shared)), pairs=len(shared)
                    )
    keep = [
        (c, n, s, t, k, a)
        for c, n, s, t, k, a, keys in samples
        if held_roots.isdisjoint(keys) and all(len(masks[x]) == 1 for x in keys)
    ]
    audit_rows = [(c, n, s, t, k, a) for c, n, s, t, k, a in keep if a is not None]
    finite_rows = [r for r in audit_rows if r[-1]]

    def grouped(rows, field):
        obs = defaultdict(list)
        for c, _, _, _, _, a in rows:
            obs[c].append(a[field])
        return original.estimate(mean(v) for v in obs.values()) if obs else None

    summary = {f: grouped(finite_rows, f) for f in ("bias", "absolute", "improvement")}
    summary["direction"] = grouped(
        [r for r in finite_rows if abs(r[-1]["gap"]) >= 50], "agreement"
    )
    summary["by_supplier"] = {}
    for bank, side, src in sorted({(r[1], r[2], r[3]) for r in keep}):
        subset = [r for r in finite_rows if r[1:4] == (bank, side, src)]
        summary["by_supplier"][f"{bank}/{side}/{src}"] = {
            field: grouped(subset, field)
            for field in ("bias", "absolute", "improvement")
        }
    summary.update(
        requests=len(audit_rows), finite=len(finite_rows), post_alias_pairs=len(keep)
    )
    return common.save(
        store,
        "audit/" + cfg["name"] + ".json",
        dict(
            reservation=cfg["reservation"],
            blocks=cfg["blocks"],
            refs=refs,
            seconds=seconds,
            metrics=dict(metrics),
            summary=summary,
            attempts=attempts,
            retained_count=res["sizes"]["retained"],
            repeat_rows=audit_rows,
        ),
    )
