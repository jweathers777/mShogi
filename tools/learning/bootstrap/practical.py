"""Lock one export, run the reserved equal-time study, and keep qualification independent."""

import math
import statistics

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, lifecycle
from . import convergence as c, decision, generation, matches

PARENT_GENERATION = "599d68fc568987dbb070d1a3617966d24aa1da599dc56df814f088810464ce73"
OLD_CATALOG = "30eb44aeb7e81421f1a2aacc91a7c1adb689abed4b05f6fc92c9b7a701ed8cd2"


def read(store, name):
    return decode(store.get(f"{c.PREFIX}/{name}.json"))


def match_settings(store, cfg, stage, name):
    short = read(store, "shortlist")
    if stage == "tie":
        if len(short["chosen"]) != 2 or name not in short["chosen"]:
            raise ValueError(
                "only the two shortlisted exports can use the historic comparison"
            )
        return dict(
            cfg,
            series="cv-tie",
            first=192,
            end=288,
            partition="development",
            slots=2,
            openings_key="openings-extension.json.gz",
            openings_sha256=OLD_CATALOG,
        )
    lock = read(store, "locked")
    cat = read(store, "catalog-v2")
    if name != lock["name"] or cat["openings_sha256"] != lock["openings_sha256"]:
        raise ValueError("fresh play requires the locked export and corrected catalog")
    if stage == "second" and read(store, "screen-192")["action"] != "continue":
        raise ValueError("second block was not selected by the first score")
    if stage not in ("first", "second"):
        raise ValueError("invalid practical stage")
    return dict(
        cfg,
        series="cv-fresh",
        first=0 if stage == "first" else 192,
        end=192 if stage == "first" else 384,
        partition="development",
        slots=2,
        openings_key=cat["openings_key"],
        openings_sha256=cat["openings_sha256"],
    )


def check_controls(cfg):
    if any(k in cfg for k in ("nodes", "first", "end", "partition", "series", "slots")):
        raise ValueError(
            "the convergence study fixes the clock, work, density and opening range"
        )


def run_matches(store, cfg, work, index, evidence):
    check_controls(cfg)
    name = cfg["candidate"]
    stage = cfg["stage"]
    plan = match_settings(store, cfg, stage, name)
    if "spare" in cfg:
        allowed = read(store, f"spares-{stage}")["needed"]
        spare = cfg["spare"]
        if type(spare) != int or spare not in allowed:
            raise ValueError("only an admitted source-matched spare may run")
        plan.update(first=spare, end=spare + 1)
    return matches.run(store, plan, work, index, evidence)


def read_range(store, cfg, evidence, name, stage, first=None, end=None):
    spec = match_settings(store, cfg, stage, name)
    catalog = generation.load_catalog(store, spec)
    return decision.read_pairs(
        store,
        evidence,
        catalog,
        spec,
        name,
        spec["first"] if first is None else first,
        spec["end"] if end is None else end,
        "development",
    )


def lock(store, cfg, work, evidence):
    short = read(store, "shortlist")
    chosen = short["chosen"]
    if not chosen:
        raise ValueError("offline comparison did not admit a model")
    name = chosen[0]
    prior = None
    if len(chosen) == 2:
        rows = [read_range(store, cfg, evidence, n, "tie") for n in chosen]
        common = [
            (a, b)
            for a, b in zip(*rows, strict=True)
            if a["pair_score"] is not None
            and b["pair_score"] is not None
            and a["family"] == b["family"]
        ]
        if len(common) != 96:
            raise ValueError(
                "all 96 original common families are required; diagnose or stop the tie-break"
            )
        diff = [b["pair_score"] - a["pair_score"] for a, b in common]
        gain = statistics.mean(diff)
        se = statistics.stdev(diff) / math.sqrt(len(diff))
        if gain > se:
            name = chosen[1]
        prior = dict(
            results=[decision.strength(r) for r in rows],
            common=len(diff),
            challenger_minus_leader=gain,
            se=se,
        )
    elif len(chosen) != 1:
        raise ValueError("expected one or two admissible models")
    model = decode(store.get(f"fits/{name}.json"))["run"]
    remote = lifecycle.store()
    provenance, data = lifecycle.read_model_export(
        work, model["model_id"], model["export_id"], remote
    )
    training = provenance["training"]
    baseline = decode(store.get("baseline.json"))
    parent = lifecycle.read_generation(work, PARENT_GENERATION, remote)
    if (
        parent["model"]["sha256"] != c.MODEL
        or training["config"]["parent_generation"] != baseline["id"]
    ):
        raise ValueError("frozen control lineage changed")
    record = dict(
        status="candidate",
        engine_revision=baseline["engine_revision"],
        parent_generation=baseline["id"],
        candidate_generation=None,
        model=dict(sha256=digest(data), export_id=model["export_id"]),
        datasets=training["datasets"],
        match=None,
        settings=dict(
            optimization_parent=PARENT_GENERATION,
            training_id=model["training_id"],
            checkpoint_step=model["checkpoint_step"],
            shortlist_sha256=digest(encode(short)),
        ),
    )
    generation_id = lifecycle.save_generation(work, record, None, remote)
    result = dict(
        name=name,
        model_id=model["model_id"],
        export_id=model["export_id"],
        generation=generation_id,
        practical_parent=PARENT_GENERATION,
        tiebreak=prior,
        openings_sha256=read(store, "catalog-v2")["openings_sha256"],
    )
    assets.put(store, f"{c.PREFIX}/locked.json", encode(result))
    return result


def outcome(count, score):
    if count == 192:
        return (
            "seek-formal-approval"
            if score >= 0.53
            else "stop"
            if score <= 0.49
            else "continue"
        )
    if count == 384:
        return "seek-formal-approval" if score >= 0.5072 else "stop"
    raise ValueError("practical decision requires a complete scheduled block")


def screen(store, cfg, work, evidence):
    stage = cfg["stage"]
    if stage not in ("first", "second"):
        raise ValueError("unknown fresh block")
    locked = read(store, "locked")
    name = locked["name"]
    target = 192 if stage == "first" else 384
    raw = read_range(store, cfg, evidence, name, stage, 0, target)
    admitted = []
    spares = []
    source_counts = {"human": 0, "legal": 0}
    spec = match_settings(store, cfg, stage, name)
    for r in raw:
        if r["pair_score"] is None:
            source = r["opening"].split("-")[0]
            key = f"admissions/{spec['series']}/{name}/{r['i']:05}.json"
            disposition = decode(evidence.get(key))
            if (
                disposition.get("cause") != "score-independent-infrastructure"
                or disposition.get("pair_sha256") != digest(encode(r))
                or not disposition.get("evidence")
            ):
                raise ValueError(
                    "unscored pair needs documented infrastructure evidence"
                )
            proof = disposition["evidence"]
            if (
                not disposition.get("reason")
                or not isinstance(proof, dict)
                or not isinstance(proof.get("key"), str)
                or digest(evidence.get(proof["key"])) != proof.get("sha256")
            ):
                raise ValueError(
                    "infrastructure diagnosis must link a verified evidence object"
                )
            i = (384 if source == "human" else 400) + source_counts[source]
            source_counts[source] += 1
            if source_counts[source] > 16:
                raise ValueError("source-matched spare pool exhausted")
            pair_key = f"matches/{spec['series']}/{name}/{i:05}/pair.json"
            if not evidence.exists(pair_key):
                spares.append(i)
                continue
            (r,) = read_range(store, cfg, evidence, name, stage, i, i + 1)
            if r["pair_score"] is None:
                raise ValueError(
                    "replacement also unscored; investigate before continuing"
                )
        admitted.append(r)
    if spares:
        result = dict(needed=spares)
        # Repeated checks can report a shrinking set; retain the initial authorization.
        key = f"{c.PREFIX}/spares-{stage}.json"
        if not store.exists(key):
            assets.put(store, key, encode(result))
        return result
    groups = {
        src: decision.strength(
            [r for r in admitted if r["opening"].startswith(src + "-")]
        )
        for src in ("human", "legal")
    }
    stats = decision.strength(admitted)
    result = dict(
        action=outcome(target, stats["score"]),
        target=target,
        locked=locked,
        result=stats,
        by_source=groups,
        unscored_original=sum(r["pair_score"] is None for r in raw),
        qualification_games=0,
        test_scored=False,
    )
    assets.put(store, f"{c.PREFIX}/screen-{target}.json", encode(result))
    return result
