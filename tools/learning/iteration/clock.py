"""One width comparison and the locked descendant's practical development games."""

import math
from statistics import mean, variance
from tools.experiments.core import decode, encode, digest
from tools.experiments.gcp import GCSStore
from tools.learning import assets, lifecycle
from tools.learning.bootstrap import decision, matches
from . import common


def arm(store, name, run):
    assets.put(store, f"fits/{name}.json", encode(dict(name=name, run=run)))
    return name


def plan(store, cfg, work):
    reservation = common.fetch(store, cfg["reservation"])
    stage = cfg["stage"]
    stages = {
        "width": ("width", 0, 96),
        "first": ("development", 0, 192),
        "second": ("development", 192, 384),
        "classical": ("development", 0, 192),
        "attribution": ("attribution", 0, 96),
    }
    if stage not in stages:
        raise ValueError("this worker only accepts approved development games")
    part, first, end = stages[stage]
    rows = common.fetch(store, reservation["banks"][part])
    catalog = {part: rows}
    catalog_ref = common.save(store, f"clocks/catalog-{part}.json.gz", catalog)
    old = common.original()
    baseline = decode(old.get("baseline.json"))
    if (
        baseline["id"] != common.CLASSICAL
        or baseline["settings"]["binary_sha256"] != common.CLASSICAL_BINARY
    ):
        raise ValueError("wrong baseline")
    assets.put(store, "baseline.json", encode(baseline))
    record = lifecycle.read_generation(work, common.F1, lifecycle.store())
    model = record["model"]
    if model["sha256"] != common.MODEL:
        raise ValueError("wrong F1 export")
    opponent = arm(
        store,
        "qualified-f1",
        dict(model_id=model["sha256"], export_id=model["export_id"]),
    )
    if stage == "width":
        run = common.fetch(store, cfg["selection"])["run"]
        name = arm(store, "width-128-pointwise", run)
    else:
        lock = common.fetch(store, cfg["selection"])
        if lock["status"] != "locked":
            raise ValueError("no eligible learned-data finalist")
        run = lock["finalist"]
        name = arm(store, "learned-finalist", run)
        if (
            stage == "second"
            and decode(store.get("clocks/first.json"))["action"] != "continue"
        ):
            raise ValueError("second block was not earned")
        if stage in ("classical", "attribution"):
            screen = common.fetch(store, cfg["pass"])
            if screen["action"] != "pass" or screen["selection"] != cfg["selection"]:
                raise ValueError("regression requires a passing locked finalist")
            opponent = (
                "classical"
                if stage == "classical"
                else arm(store, "matched-old-control", lock["control"])
            )
    return catalog, dict(
        cfg,
        first=first,
        end=end,
        slots=2,
        series="msh556-" + stage,
        partition=part,
        candidate=name,
        opponent=opponent,
        openings_key=catalog_ref["key"],
        openings_sha256=catalog_ref["sha256"],
    )


def summarize(store, cfg, work):
    catalog, series = plan(store, cfg, work)
    stage = cfg["stage"]
    evidence = GCSStore(common.EVIDENCE)
    reader_cfg = dict(series, match_image=cfg["match_image"])
    rows = decision.read_pairs(
        store,
        evidence,
        catalog,
        reader_cfg,
        series["candidate"],
        series["first"],
        series["end"],
        series["partition"],
    )
    if stage == "second":
        before = decode(store.get("clocks/first.json"))
        if before["selection"] != cfg["selection"] or before["action"] != "continue":
            raise ValueError("first block lock changed")
        rows = before["rows"] + rows
    if any(r["pair_score"] is None for r in rows):
        raise ValueError(
            "unscored technical pair: verify the reports and apply same-source replacement"
        )
    strata = {
        s: [r for r in rows if r["opening"].startswith(s + "-")]
        for s in ["human", "legal"]
    }
    if len({r["family"] for r in rows}) != len(rows) or any(
        len(v) * 2 != len(rows) for v in strata.values()
    ):
        raise ValueError("dependent families or unequal weights")
    scores = {s: [r["pair_score"] for r in v] for s, v in strata.items()}
    score = sum(mean(a) for a in scores.values()) / 2
    se = math.sqrt(sum(variance(a) / len(a) for a in scores.values()) / 4)
    if stage == "width":
        action = "128" if score > 0.5 + se else "64"
    elif stage == "first":
        action = "pass" if score >= 0.53 else "stop" if score <= 0.49 else "continue"
    elif stage == "second":
        action = "pass" if score >= 0.5144 else "stop"
    else:
        action = "clear-regression" if score + 1.959964 * se < 0.5 else "measured"
    ref = common.save(
        store,
        f"clocks/{stage}.json",
        dict(
            action=action,
            score=score,
            se=se,
            interval=[score - 1.959964 * se, score + 1.959964 * se],
            selection=cfg["selection"],
            overall=decision.strength(rows),
            sources={s: decision.strength(a) for s, a in strata.items()},
            rows=rows,
            settings=reader_cfg,
        ),
    )
    return dict(result=ref, action=action, score=score, se=se)


def run(store, cfg, work, index):
    _, series = plan(store, cfg, work)
    return matches.run(store, series, work, index, GCSStore(common.EVIDENCE))
