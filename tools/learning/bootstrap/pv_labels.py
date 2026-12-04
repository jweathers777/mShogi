"""Collect an ordered prefix of distinct search lines and validate their teacher preferences."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import math
import subprocess
import time

from tools.experiments.core import decode, digest, encode, file_hash
from tools.learning import generate
from . import audit, matches, pv_data as d


def checked(store, cfg, key):
    ref = dict(key=f"{d.PREFIX}/{key}", sha256=cfg["input_sha256"])
    return decode(d.fetch(store, ref))


def inputs(store, ref):
    raw = gzip.decompress(d.fetch(store, ref))
    if len(raw) % 33:
        raise ValueError("invalid input role table")
    roles = {raw[i : i + 32]: raw[i + 32] for i in range(0, len(raw), 33)}
    for hx in d.prior_successors(store):
        key = bytes.fromhex(hx)
        roles[key] = roles.get(key, 0) | d.PROTECTED
    return roles


def native(model, rows):
    proc = subprocess.run(
        ["/opt/engines/chess_pv", model, d.MODEL],
        input=b"".join(encode(r) for r in rows),
        capture_output=True,
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode()[-1500:])
    return [decode(line) for line in proc.stdout.splitlines()]


def requests(model, rows):
    with ThreadPoolExecutor(2) as pool:
        groups = list(
            pool.map(lambda part: native(model, part), [rows[::2], rows[1::2]])
        )
    iters = list(map(iter, groups))
    return [next(iters[i % 2]) for i in range(len(rows))]


def collect(store, cfg, work, index):
    res = checked(store, cfg, "reservation.json")
    player, _ = matches.stage_players(store, work, d.CANDIDATE)
    if player["model_identity"] != d.MODEL or not 0 <= cfg["first"] < cfg["end"] <= len(
        res["shards"]
    ):
        raise ValueError("invalid source or range")
    refs = []
    for i in range(cfg["first"] + index, cfg["end"], cfg["tasks"]):
        ref = res["shards"][i]
        key = f"{d.PREFIX}/labels/{i:05}.json.gz"
        if store.exists(key):
            raw = store.get(key)
            saved = decode(gzip.decompress(raw))
        else:
            start = time.monotonic()
            rows = decode(gzip.decompress(d.fetch(store, ref)))
            output = requests(player["model_path"], rows)
            for row, obs in zip(rows, output, strict=True):
                if generate.input_key(obs["root"]).hex() != row["root"]:
                    raise ValueError(
                        "native root differs from selected original sample"
                    )
            saved = dict(
                source=ref,
                reservation=cfg["input_sha256"],
                model=d.MODEL,
                helper_sha256=file_hash("/opt/engines/chess_pv"),
                image=cfg["image"],
                rows=output,
            )
            raw = d.packed(saved)
            d.save(store, f"labels/{i:05}.json.gz", raw)
            print(
                f"completed shard {i} of {len(rows)} histories in {time.monotonic()-start:.1f}s",
                flush=True,
            )
        if (
            saved["source"] != ref
            or saved["reservation"] != cfg["input_sha256"]
            or saved["model"] != d.MODEL
            or saved["helper_sha256"] != file_hash("/opt/engines/chess_pv")
        ):
            raise ValueError("cached labels from different source or teacher")
        refs.append(dict(key=key, sha256=digest(raw)))
    return dict(shards=refs)


def admit(row, obs, roles, used):
    branches = obs["branches"]
    if len(branches) != 2:
        return "identical" if obs["teacher"] and obs["incumbent"] else "no_choice", []
    if any(b["reason"] for b in branches):
        return " / ".join(str(b["reason"] or "eligible") for b in branches), []
    keys = [bytes.fromhex(row["root"])] + [
        generate.input_key(b[k]) for b in branches for k in ("child", "tip")
    ]
    if any((roles.get(k, 0) | used.get(k, 0)) & ~row["role"] for k in keys):
        return "cross_split_alias", []
    if keys[2] == keys[4]:
        return "identical_tip", []
    return "admitted", keys


def merge(store, cfg):
    res = checked(store, cfg, "reservation.json")
    role = inputs(store, res["aliases"])
    used, seen, chosen, provenance, all_aliases = {}, set(), [], [], set()
    counts = Counter()
    branch_counts = Counter()
    end = cfg["end"]
    if not 0 < end <= len(res["shards"]):
        raise ValueError("invalid consolidation range")
    for i, ref in enumerate(res["shards"][:end]):
        raw = store.get(f"{d.PREFIX}/labels/{i:05}.json.gz")
        data = decode(gzip.decompress(raw))
        if (
            data["source"],
            data["reservation"],
            data["model"],
            data["helper_sha256"],
        ) != (ref, cfg["input_sha256"], d.MODEL, cfg["helper_sha256"]):
            raise ValueError("collector provenance mismatch")
        provenance.append(digest(raw))
        for row, obs in zip(
            decode(gzip.decompress(d.fetch(store, ref))), data["rows"], strict=True
        ):
            for branch in obs["branches"]:
                all_aliases.update(
                    generate.input_key(branch[k])
                    for k in ("child", "tip")
                    if k in branch
                )
            if len(chosen) == d.TARGET:
                counts["after_target"] += 1
                continue
            for b in obs["branches"]:
                reason = b["reason"] or "eligible"
                if reason == "fallback_or_checked_tip":
                    reason = (
                        "low_material_fallback"
                        if len(b["tip"][0]) <= 5
                        else "checked_tip"
                    )
                if reason == "nonfinite_pv" and not b["shallow_depth"]:
                    reason = "no_completed_iteration"
                branch_counts[reason] += 1
            code, keys = admit(row, obs, role, used)
            if code == "admitted" and (
                keys[0] in seen or len(set(b["move"] for b in obs["branches"])) != 2
            ):
                code = "duplicate_root_or_action"
            counts[code] += 1
            if code == "admitted":
                used.update((k, row["role"]) for k in keys)
                seen.add(keys[0])
                chosen.append(dict(**row, branches=obs["branches"]))
    output = dict(
        pairs=len(chosen),
        families=len({r["family"] for r in chosen}),
        attempted=sum(counts.values()),
        counts=counts,
        branch_counts=branch_counts,
        prior_successors=d.PRIOR_SUCCESSORS,
        labels=provenance,
        reservation=cfg["input_sha256"],
        helper_sha256=cfg["helper_sha256"],
    )
    if cfg.get("finish"):
        if (
            end != len(res["shards"])
            and len(chosen) != d.TARGET
            and not cfg.get("budget_limited")
        ):
            raise ValueError("unapproved early stop")
        output["pairs_data"] = d.save(store, "pairs.json.gz", d.packed(chosen))
        output["new_aliases"] = d.save(
            store,
            "new-aliases.bin.gz",
            gzip.compress(b"".join(sorted(all_aliases)), mtime=0),
        )
        output["fit_yield"] = len(chosen) >= 4096 and output["families"] >= 1024
        d.save(store, "corpus.json", encode(output))
    else:
        d.save(store, f"yield-through-{end:05}.json", encode(output))
    return {k: v for k, v in output.items() if k != "labels"}


def repeat(store, cfg, work, index):
    corpus = checked(store, cfg, "corpus.json")
    pairs = decode(gzip.decompress(d.fetch(store, corpus["pairs_data"])))
    repeats = list(enumerate(pairs))[15::16][index :: cfg["tasks"]]
    model = matches.stage_players(store, work, d.CANDIDATE)[0]["model_path"]
    if file_hash("/opt/engines/chess_pv") != corpus["helper_sha256"]:
        raise ValueError("repeat judge differs")
    queries = [
        dict(moves=r["moves"], repeat=[b["move"] for b in r["branches"]])
        for _, r in repeats
    ]
    values = requests(model, queries)
    result = dict(
        corpus=cfg["input_sha256"],
        values=[(i, v) for (i, _), v in zip(repeats, values, strict=True)],
    )
    return d.save(store, f"repeat-{index:02}.json.gz", d.packed(result))


def reliability(store, cfg):
    corpus = checked(store, cfg, "corpus.json")
    pairs = decode(gzip.decompress(d.fetch(store, corpus["pairs_data"])))
    selected = list(range(15, len(pairs), 16))
    observations = {}
    for i in range(cfg["repeat_tasks"]):
        part = decode(gzip.decompress(store.get(f"{d.PREFIX}/repeat-{i:02}.json.gz")))
        if (
            part["corpus"] != cfg["input_sha256"]
            or [j for j, _ in part["values"]] != selected[i :: cfg["repeat_tasks"]]
        ):
            raise ValueError("repeat source or stride mismatch")
        observations.update(part["values"])
    values = []
    for j in selected:
        r = pairs[j]
        deep = [b["judge"]["child_cp"] for b in r["branches"]]
        gap = deep[1] - deep[0]
        repeated = observations[j]

        def child(v):
            if v["kind"] in ("finite", "mate"):
                return v["child_cp"]
            if v["kind"] == "claim":
                return 0
            return None

        a, b = map(child, repeated)
        # An unexplained incomplete repeat cannot count as agreement.
        direction = None if a is None or b is None else (b > a) - (b < a)
        values.append(
            (r["family"], r["source"], gap, int(direction == ((gap > 0) - (gap < 0))))
        )
    groups = {}
    for name, predicate in (
        ("material", lambda g: abs(g) >= 50),
        ("small", lambda g: 0 < abs(g) < 50),
        ("tied", lambda g: g == 0),
    ):
        for source in ("all", "book", "legal"):
            groups[f"{name}-{source}"] = audit.cluster(
                (f, hit)
                for f, s, g, hit in values
                if predicate(g) and (s == source or source == "all")
            )
    overall = groups["material-all"]
    n = overall["families"]
    # Each independent family contributes one bounded mean in [0,1].
    lower = max(0.0, overall["mean"] - math.sqrt(math.log(40) / (2 * n))) if n else 0.0
    passed = lower > 0.5
    output = dict(
        corpus=cfg["input_sha256"],
        yield_pass=corpus["fit_yield"],
        reliability_pass=passed,
        fit=bool(corpus["fit_yield"] and passed),
        groups=groups,
        repeated=len(values),
        material_lower_95=lower,
        interval="two-sided family Hoeffding",
    )
    d.save(store, "reliability.json", encode(output))
    return output


def run(store, cfg, work, index):
    op = cfg["operation"]
    if op == "pv-label":
        return collect(store, cfg, work, index)
    if op == "pv-repeat":
        return repeat(store, cfg, work, index)
    return merge(store, cfg) if op == "pv-merge" else reliability(store, cfg)
